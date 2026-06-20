# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""SessionManager — registry and lifecycle for all AgentSession instances."""

import asyncio
import queue
import threading
import uuid
from typing import Optional

from aia.log import get_logger

_log = get_logger("core.session_manager")


class SessionEntry:
    """Holds one AgentSession along with its display metadata and runtime state."""

    def __init__(
        self,
        name: str,
        session,  # AgentSession — not typed to avoid circular imports
        agent_slug: Optional[str],
        is_background: bool = False,
        id: Optional[str] = None,
    ) -> None:
        self.id = id or str(uuid.uuid4())
        self.name = name  # mutable — updated by rename
        self.session = session
        self.agent_slug = agent_slug
        self.is_background = is_background
        # Per-session event queue: ("token", str) | ("done", dict) | ("error", Exception)
        self.output_queue: queue.Queue = queue.Queue()
        self._running = False
        self._lock = threading.Lock()

    def set_running(self, value: bool) -> None:
        with self._lock:
            self._running = value

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running


class SessionManager:
    """
    Registry of all active AgentSession instances.

    Maintains:
    - An ordered list of sessions (creation order), keyed internally by UUID.
    - A foreground pointer (UUID of the session that receives user input).
    - A deferred bus-event queue for background session lifecycle events.
    - Per-agent counters for auto-naming (prime-1, researcher-1, researcher-2, ...).
    """

    def __init__(self) -> None:
        self._sessions: dict[str, SessionEntry] = {}  # id → entry
        self._order: list[str] = []  # ordered list of ids
        self._foreground: str = ""  # id of the foreground session
        self._events: queue.Queue = queue.Queue()
        self._counters: dict[str, int] = {}
        self._event_loop: Optional[asyncio.AbstractEventLoop] = None
        self._event_signal: Optional[asyncio.Event] = None
        self._event_signal_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _next_name(self, slug: str) -> str:
        count = self._counters.get(slug, 0) + 1
        self._counters[slug] = count
        return f"{slug}-{count}"

    def _find_id_by_name(self, name: str) -> Optional[str]:
        for sid, entry in self._sessions.items():
            if entry.name == name:
                return sid
        return None

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------

    def create_main(self, session, agent_slug: Optional[str] = None) -> str:
        """Register the first (foreground) session. Returns the auto-generated session name."""
        slug = agent_slug or session.current_agent_name or "prime"
        name = self._next_name(slug)
        entry = SessionEntry(name=name, session=session, agent_slug=agent_slug, is_background=False)
        self._sessions[entry.id] = entry
        self._order.append(entry.id)
        self._foreground = entry.id
        _log.debug("session_manager: main session created as %r (id=%s)", name, entry.id)
        return name

    def create_sub(self, agent_slug: str, session) -> str:
        """Register a new sub-agent session. Returns the auto-generated session name."""
        name = self._next_name(agent_slug)
        entry = SessionEntry(name=name, session=session, agent_slug=agent_slug, is_background=True)
        self._sessions[entry.id] = entry
        self._order.append(entry.id)
        _log.debug("session_manager: sub session created as %r (id=%s)", name, entry.id)
        return name

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def switch(self, name: str) -> bool:
        """Set the foreground session by name. Returns False if the name is unknown."""
        sid = self._find_id_by_name(name)
        if sid is None:
            return False
        self._foreground = sid
        _log.debug("session_manager: foreground → %r", name)
        return True

    def close(self, name: str) -> bool:
        """
        Remove a session from the registry.

        Cannot close the currently active foreground session.
        Returns True on success, False otherwise.
        """
        sid = self._find_id_by_name(name)
        if sid is None:
            return False
        if sid == self._foreground:
            _log.debug("session_manager: refused to close foreground session %r", name)
            return False
        del self._sessions[sid]
        self._order.remove(sid)
        _log.debug("session_manager: closed session %r", name)
        return True

    def rename(self, new_name: str) -> tuple[bool, str]:
        """
        Rename the current foreground session.

        Returns (True, "") on success.
        Returns (False, error_message) if the name is already in use.
        """
        entry = self.foreground_entry
        if entry is None:
            return False, "No active session."
        for sid, e in self._sessions.items():
            if e.name == new_name and sid != self._foreground:
                return False, f"Session name {new_name!r} is already in use."
        old_name = entry.name
        entry.name = new_name
        _log.debug("session_manager: renamed %r → %r", old_name, new_name)
        return True, ""

    # ------------------------------------------------------------------
    # Foreground access
    # ------------------------------------------------------------------

    @property
    def foreground_name(self) -> str:
        entry = self.foreground_entry
        return entry.name if entry else ""

    @property
    def foreground_entry(self) -> Optional[SessionEntry]:
        return self._sessions.get(self._foreground)

    @property
    def foreground_session(self):
        """The AgentSession for the current foreground session."""
        entry = self.foreground_entry
        return entry.session if entry else None

    # ------------------------------------------------------------------
    # Listing
    # ------------------------------------------------------------------

    def all_entries(self) -> list[SessionEntry]:
        """All sessions in creation order."""
        return [self._sessions[sid] for sid in self._order if sid in self._sessions]

    # ------------------------------------------------------------------
    # Notifications
    # ------------------------------------------------------------------

    def attach_event_signal(
        self,
        loop: asyncio.AbstractEventLoop,
        event_signal: asyncio.Event,
    ) -> None:
        """Attach an asyncio event signal that is set on post_event/post_notification."""
        with self._event_signal_lock:
            self._event_loop = loop
            self._event_signal = event_signal

    def _notify_event_signal(self) -> None:
        """Wake the interactive event loop if an event signal is attached."""
        with self._event_signal_lock:
            loop = self._event_loop
            signal = self._event_signal
        if loop is None or signal is None:
            return
        loop.call_soon_threadsafe(signal.set)

    # ------------------------------------------------------------------
    # Deferred bus-event queue
    # ------------------------------------------------------------------

    def post_bus_event(self, event: object) -> None:
        """Enqueue a typed bus event for deferred dispatch by the interactive loop.

        Safe to call from any thread or asyncio task.
        """
        self._events.put(event)
        self._notify_event_signal()

    def drain_bus_events(self) -> list:
        """Consume and return all pending bus events. Non-blocking."""
        events: list = []
        while True:
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                break
        return events

    def has_pending_bus_events(self) -> bool:
        """Return True if there is at least one pending bus event."""
        return not self._events.empty()

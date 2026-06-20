# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.


from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from textual.widget import Widget
from textual.worker import Worker

from aia.config.defaults import ProviderCredentials
from aia.core.directory_allowlist import DirectoryAllowlist
from aia.core.dispatcher import AgentDispatcher
from aia.core.events import (
    DirectoryChecked,
    SubagentCompleted,
    SubagentFailed,
    ThinkingEmitted,
    TokenEmitted,
    ToolAttempted,
    ToolBlocked,
    ToolCallDecision,
    ToolCallRequested,
    ToolCancelled,
    ToolExecuted,
    TurnCancelled,
    UsageSampled,
)
from aia.core.session import AgentSession
from aia.core.session_manager import SessionManager
from aia.log import get_logger
from aia.ui.messages import (
    DirectoryDenied,
    PermissionRequired,
    SessionFailed,
    SessionReady,
    SubSessionComplete,
    SubSessionFailed,
    SubSessionStarted,
    ThinkingReceived,
    TokenReceived,
    ToolFinished,
    ToolStarted,
    TurnComplete,
    TurnFailed,
    TurnStarted,
    UsageUpdated,
)

if TYPE_CHECKING:
    from aia.ee.telemetry import TelemetryEmitter  # type: ignore[import]

_log = get_logger("ui.session_ctrl")

# Human-readable label for a tool+operation combination.
_TOOL_LABELS: dict[str, str] = {
    "read_file": "Read file",
    "write_file": "Write file",
    "edit_file": "Edit file",
    "delete_file": "Delete file",
    "run_command": "Run command",
    "list_directory": "List directory",
    "search_files": "Search files",
    "web_search": "Web search",
    "web_fetch": "Fetch URL",
    "spawn_agent": "Launch sub-agent",
}


def _tool_label(tool_name: str, operation: str | None = None) -> str:
    if operation:
        return f"{_TOOL_LABELS.get(tool_name, tool_name)} — {operation}"
    return _TOOL_LABELS.get(tool_name, tool_name)


class SessionController:
    """Bridges aia core (AgentSession / EventBus) and the Textual UI layer.

    Constructed in cli/main.py and passed into AiaApp. The UI never imports
    from aia.core directly — all communication flows through this controller
    via Textual Messages posted to ``message_target``.
    """

    def __init__(
        self,
        creds: ProviderCredentials,
        message_target: Widget,
        yolo: bool = False,
        agent_name: str | None = None,
        model_id: str | None = None,
        allowlist: DirectoryAllowlist | None = None,
        emitter: "TelemetryEmitter | None" = None,
    ) -> None:
        self._creds = creds
        self._target = message_target
        self._yolo = yolo
        self._agent_name = agent_name
        self._model_id = model_id
        self._allowlist = allowlist
        self._emitter = emitter

        self._manager = SessionManager()
        self._session: AgentSession | None = None
        self._active_worker: Worker | None = None
        self._token_usage: tuple[int, int] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._current_tool_path: str | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Create the first AgentSession and post SessionReady or SessionFailed."""
        self._loop = asyncio.get_running_loop()
        try:
            session = AgentDispatcher.create(
                creds=self._creds,
                agent_name=self._agent_name,
                model_id=self._model_id,
                yolo=self._yolo,
            )
            self._session = session
            self._manager.create_main(session, agent_slug=self._agent_name or "prime")
            self._subscribe_to_bus(session.bus)

            self._target.post_message(
                SessionReady(
                    agent_name=session.current_agent_name,
                    model_id=session.current_model_id,
                    model_info=session.current_model_info,
                )
            )
        except Exception as exc:
            _log.error("Session init failed: %s", exc, exc_info=True)
            self._target.post_message(SessionFailed(reason=str(exc)))

    def shutdown(self) -> None:
        """Cancel any active worker and clean up."""
        if self._active_worker is not None and self._active_worker.is_running:
            self._active_worker.cancel()

    # ------------------------------------------------------------------
    # EventBus subscriptions
    # ------------------------------------------------------------------

    def _subscribe_to_bus(self, bus) -> None:
        bus.subscribe(TokenEmitted, self._on_token, name="ctrl.token")
        bus.subscribe(ThinkingEmitted, self._on_thinking, name="ctrl.thinking")
        bus.subscribe(ToolAttempted, self._on_tool_attempted, name="ctrl.tool_attempted")
        bus.subscribe(ToolExecuted, self._on_tool_executed, name="ctrl.tool_executed")
        bus.subscribe(ToolCancelled, self._on_tool_cancelled, name="ctrl.tool_cancelled")
        bus.subscribe(ToolBlocked, self._on_tool_blocked, name="ctrl.tool_blocked")
        bus.subscribe(UsageSampled, self._on_usage, name="ctrl.usage")
        bus.subscribe(DirectoryChecked, self._on_directory_checked, name="ctrl.dir_checked")
        bus.subscribe(SubagentCompleted, self._on_subagent_completed, name="ctrl.sub_done")
        bus.subscribe(SubagentFailed, self._on_subagent_failed, name="ctrl.sub_failed")
        bus.subscribe_hook(
            ToolCallRequested,
            self._handle_tool_call_requested,
            name="ctrl.permission",
        )

    def _on_token(self, event: TokenEmitted) -> None:
        self._target.post_message(TokenReceived(content=event.content))

    def _on_thinking(self, event: ThinkingEmitted) -> None:
        self._target.post_message(ThinkingReceived(content=event.content))

    def _on_tool_attempted(self, event: ToolAttempted) -> None:
        label = _tool_label(event.tool_name)
        self._current_tool_path = event.path
        self._target.post_message(
            ToolStarted(tool_name=event.tool_name, path=event.path, label=label)
        )

    def _on_tool_executed(self, event: ToolExecuted) -> None:
        label = _tool_label(event.tool_name)
        self._target.post_message(
            ToolFinished(
                tool_name=event.tool_name,
                label=label,
                success=event.success,
                path=self._current_tool_path,
            )
        )
        self._current_tool_path = None

    def _on_tool_cancelled(self, event: ToolCancelled) -> None:
        label = _tool_label(event.tool_name)
        self._target.post_message(
            ToolFinished(tool_name=event.tool_name, label=label, success=False, path=event.path)
        )
        self._current_tool_path = None

    def _on_tool_blocked(self, event: ToolBlocked) -> None:
        label = _tool_label(event.tool_name)
        self._target.post_message(
            ToolFinished(tool_name=event.tool_name, label=label, success=False, path=None)
        )

    def _on_usage(self, event: UsageSampled) -> None:
        self._token_usage = (event.input_tokens, event.context_window)
        self._target.post_message(
            UsageUpdated(input_tokens=event.input_tokens, context_window=event.context_window)
        )

    def _on_directory_checked(self, event: DirectoryChecked) -> None:
        if not event.allowed:
            self._target.post_message(DirectoryDenied(path=event.path))

    def _on_subagent_completed(self, event: SubagentCompleted) -> None:
        output = event.payload.final_output if event.payload else ""
        self._target.post_message(
            SubSessionComplete(
                session_id=event.session_name,
                name=event.session_name,
                output=output,
            )
        )

    def _on_subagent_failed(self, event: SubagentFailed) -> None:
        self._target.post_message(
            SubSessionFailed(
                session_id=event.session_name,
                name=event.session_name,
                error=event.message,
            )
        )

    def _handle_tool_call_requested(self, event: ToolCallRequested) -> ToolCallDecision:
        """Permission hook — bridges the LangGraph thread to the Textual UI.

        Creates an asyncio.Future, posts PermissionRequired so the UI can
        mount a ConfirmWidget, then blocks the LangGraph thread until the
        UI resolves the future via approve() or deny().
        """
        if self._yolo:
            return ToolCallDecision(approved=True)

        loop = self._loop
        if loop is None:
            _log.error("No event loop stored — denying tool call for %s", event.tool_name)
            return ToolCallDecision(approved=False, reason="No event loop available")

        future: asyncio.Future[bool] = loop.create_future()

        self._target.post_message(
            PermissionRequired(
                tool_name=event.tool_name,
                path=event.path,
                args=event.args,
                future=future,
            )
        )

        # Block the calling (LangGraph) thread until the UI resolves the future.
        async def _await_decision() -> bool:
            return await future

        approved = asyncio.run_coroutine_threadsafe(_await_decision(), loop).result()

        return ToolCallDecision(approved=approved)

    # ------------------------------------------------------------------
    # User intent
    # ------------------------------------------------------------------

    def send(self, prompt: str, cwd: str) -> Worker:
        """Submit a user prompt to the active session.

        Returns the Worker so the caller can track it. The @work decorator
        is not used here so that the controller remains a plain class
        (not a Textual widget). The caller (Conversation widget) uses
        run_worker() to schedule this coroutine.
        """
        return self._target.run_worker(
            self._run_turn(prompt, cwd),
            name="agent-turn",
            group="turns",
            exclusive=True,
        )

    async def _run_turn(self, prompt: str, cwd: str) -> None:
        self._target.post_message(TurnStarted(prompt=prompt))
        session = self._session
        if session is None:
            self._target.post_message(TurnFailed(error="No active session."))
            return
        directory_allowed = self._allowlist is not None and self._allowlist.is_allowed(cwd)
        try:
            state = await session.run_streaming(
                task=prompt,
                directory_scope=cwd,
                directory_allowed=directory_allowed,
            )
            steps = state.get("turn_execution_history", [])
            final_output = state.get("final_output", "")
            self._target.post_message(TurnComplete(final_output=final_output, steps=steps))
        except Exception as exc:
            _log.error("Turn failed: %s", exc, exc_info=True)
            self._target.post_message(TurnFailed(error=str(exc)))

    def cancel_turn(self) -> None:
        """Cancel the active agent turn worker and reset UI state."""
        from aia.ui.messages import TurnFailed

        cancelled = False
        workers = self._target.workers
        for worker in workers:
            if worker.group == "turns" and worker.is_running:
                worker.cancel()
                cancelled = True
        if cancelled:
            _log.info("Turn cancelled by user.")
            if self._session is not None:
                self._session.bus.emit(TurnCancelled())
            self._target.post_message(TurnFailed(error="Cancelled."))

    def launch_sub_agent(self, agent_name: str, prompt: str, cwd: str) -> Worker:
        """Launch a sub-agent in the background."""
        session_id = f"sub-{agent_name}"
        self._target.post_message(SubSessionStarted(session_id=session_id, name=agent_name))
        return self._target.run_worker(
            self._run_sub_agent(agent_name, prompt, cwd, session_id),
            name=f"sub-{agent_name}",
            group="sub-agents",
        )

    async def _run_sub_agent(self, agent_name: str, prompt: str, cwd: str, session_id: str) -> None:
        try:
            sub_session = AgentDispatcher.create(
                creds=self._creds,
                agent_name=agent_name,
                yolo=self._yolo,
            )
            state = await sub_session.run_streaming(task=prompt, directory_scope=cwd)
            output = state.get("final_output", "")
            self._target.post_message(
                SubSessionComplete(session_id=session_id, name=agent_name, output=output)
            )
        except Exception as exc:
            _log.error("Sub-agent %r failed: %s", agent_name, exc, exc_info=True)
            self._target.post_message(
                SubSessionFailed(session_id=session_id, name=agent_name, error=str(exc))
            )

    # ------------------------------------------------------------------
    # Permission resolution
    # ------------------------------------------------------------------

    def approve(self, future: asyncio.Future[bool]) -> None:
        """Resolve a pending PermissionRequired as approved."""
        if not future.done():
            future.get_loop().call_soon_threadsafe(future.set_result, True)

    def deny(self, future: asyncio.Future[bool]) -> None:
        """Resolve a pending PermissionRequired as denied."""
        if not future.done():
            future.get_loop().call_soon_threadsafe(future.set_result, False)

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    async def new_session(self, agent_name: str | None = None) -> str:
        """Create and register a new foreground session. Returns the session name."""
        session = AgentDispatcher.create(
            creds=self._creds,
            agent_name=agent_name,
            yolo=self._yolo,
        )
        self._session = session
        name = self._manager.create_main(session, agent_slug=agent_name or "prime")
        self._subscribe_to_bus(session.bus)
        return name

    async def switch_session(self, session_id: str) -> None:
        """Switch the foreground session by name."""
        self._manager.switch(session_id)
        entry = self._manager.foreground_entry
        if entry is not None:
            self._session = entry.session

    def list_sessions(self) -> list[dict]:
        """Return all sessions as serialisable dicts for the UI."""
        entries = self._manager.all_entries()
        result = []
        for entry in entries:
            session = entry.session
            model_info = session.current_model_info if session else None
            model_label = (model_info.name if model_info else None) or (
                session.current_model_id if session else ""
            )
            result.append(
                {
                    "name": entry.name,
                    "model": model_label,
                    "running": entry.is_running,
                }
            )
        return result

    def foreground_session_name(self) -> str:
        return self._manager.foreground_name

    def rename_session(self, new_name: str) -> tuple[bool, str]:
        """Rename the current foreground session."""
        return self._manager.rename(new_name)

    def close_session(self, name: str) -> tuple[bool, str]:
        """Close a named session. Returns (ok, error_message)."""
        if name == self._manager.foreground_name:
            return False, "active"
        if not self._manager.close(name):
            return False, "not_found"
        return True, ""

    # ------------------------------------------------------------------
    # Delegation to active session
    # ------------------------------------------------------------------

    def switch_model(self, model_id: str) -> bool:
        if self._session is None:
            return False
        return self._session.switch_model(model_id)

    def compact(self) -> dict:
        """Compact the active session. Synchronous/blocking — run in a worker.

        Returns dict with keys: message_count (int), summary (str).
        Raises RuntimeError if nothing to compact.
        """
        if self._session is None:
            raise RuntimeError("No active session.")
        result = self._session.compact()
        self._session.reset_token_usage()
        return result

    def switch_agent(self, agent_name: str | None) -> bool:
        if self._session is None:
            return False
        return self._session.switch_agent(agent_name)

    def list_agents(self) -> list[dict]:
        """Return all discoverable agents as serialisable dicts for the UI."""
        from aia.context.loader import list_available_agents

        result = []
        for slug, config in list_available_agents():
            result.append(
                {
                    "slug": slug,
                    "name": config.name or slug,
                    "description": config.description or "",
                    "source_file": config.source_file or "",
                }
            )
        return result

    # ------------------------------------------------------------------
    # Read-only state
    # ------------------------------------------------------------------

    @property
    def model_id(self) -> str:
        return self._session.current_model_id if self._session else ""

    @property
    def agent_name(self) -> str | None:
        return self._session.current_agent_name if self._session else None

    @property
    def token_usage(self) -> tuple[int, int] | None:
        return self._token_usage

    @property
    def session_name(self) -> str:
        return self._manager.foreground_name

    @property
    def is_busy(self) -> bool:
        workers = self._target.workers
        return any(w.group == "turns" and w.is_running for w in workers)

    def list_models(self) -> list[dict]:
        """Return all configured models with availability and active status.

        Models are grouped by service. Only models whose service has a
        configured credential are marked ``available``.
        """
        from aia.core.models import _load_models_from_config, get_available_models

        all_models = _load_models_from_config()
        available_ids = {m.id for m in get_available_models(self._creds)}
        active_id = self.model_id

        # Preserve service grouping order from config
        seen_services: list[str] = []
        result: list[dict] = []
        for m in all_models:
            service_label = m.service.value
            if service_label not in seen_services:
                seen_services.append(service_label)
            result.append(
                {
                    "id": m.id,
                    "name": m.name,
                    "service": service_label,
                    "description": m.description,
                    "available": m.id in available_ids,
                    "active": m.id == active_id,
                }
            )
        return result

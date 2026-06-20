# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import dataclasses
from abc import ABC
from typing import Any, Callable, Literal, Optional
from aia.log import get_logger

SessionOutcome = Literal["success", "error", "init_failed"]


# ---------------------------------------------------------------------------
# Hook system base types
# ---------------------------------------------------------------------------


class HookResponse(ABC):
    """
    Base class for all hook responses.

    Hook handlers return a subclass instance to claim the response, or None
    to pass through to the next subscriber.
    """


class HookEvent(ABC):
    """
    Base class for all interceptable events.

    Unlike notification events (used with emit()), hook events expect a typed
    response from a subscriber. Emitters call bus.emit_hook() and receive a
    HookResponse back. Handlers return a HookResponse or None to pass through.
    """


_log = get_logger("core.events")


# ---------------------------------------------------------------------------
# Graph-level events
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class TokenEmitted:
    content: str


@dataclasses.dataclass
class ThinkingEmitted:
    content: str


@dataclasses.dataclass
class PlanCreated:
    plan_text: str
    steps: list
    step_count: int


@dataclasses.dataclass
class ToolAttempted:
    tool_name: str
    operation: str
    path: Optional[str]


@dataclasses.dataclass
class ToolBlocked:
    tool_name: str
    reason: str
    operation: str = "unknown"


@dataclasses.dataclass
class ToolExecuted:
    tool_name: str
    success: bool
    output: str
    operation: str = "unknown"


# ---------------------------------------------------------------------------
# Hook events and responses
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class ToolCallDecision(HookResponse):
    """
    Response to a ToolCallRequested hook.

    approved: True to allow the tool call, False to block it.
    reason:   Optional explanation surfaced in logs and tool output.
    """

    approved: bool
    reason: Optional[str] = None


@dataclasses.dataclass
class ToolCallRequested(HookEvent):
    """
    Emitted before a confirmed tool executes.

    Subscribers return ToolCallDecision to approve or deny the call.
    First non-None response wins. Falls back to ToolCallDecision(approved=False)
    when no subscriber responds — fail-safe by default.

    Replaces ConfirmRequested. Use bus.subscribe_hook() and bus.emit_hook().
    """

    tool_name: str
    path: Optional[str]
    args: dict


@dataclasses.dataclass
class UsageSampled:
    input_tokens: int
    context_window: int


@dataclasses.dataclass
class LlmCallCompleted:
    """Emitted after every LLM invocation with structural metadata (never scrubbed)."""

    node: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    reasoning_level: Optional[str] = None


@dataclasses.dataclass
class ToolCancelled:
    """Emitted when a ToolCallRequested hook is denied."""

    tool_name: str
    path: Optional[str]
    operation: str = "unknown"
    reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Session-level events
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class SubAgentPayload:
    """Payload carried by SubagentCompleted."""

    final_output: str
    turn_execution_history: list


@dataclasses.dataclass
class SubagentCompleted:
    session_name: str
    payload: Optional[SubAgentPayload]


@dataclasses.dataclass
class SubagentFailed:
    session_name: str
    message: str


@dataclasses.dataclass
class InfoEmitted:
    message: str


@dataclasses.dataclass
class DirectoryChecked:
    """Emitted after the directory trust check in headless or interactive mode."""

    path: str
    allowed: bool


@dataclasses.dataclass
class SessionInitFailed:
    """Emitted when session creation fails (model error, agent not found, etc.)."""

    reason: str


@dataclasses.dataclass
class SessionStarted:
    """Emitted after a session is successfully created and ready to accept tasks."""

    agent_name: str
    model_id: str


@dataclasses.dataclass
class TurnCancelled:
    """Emitted when the user cancels an in-progress agent turn."""


# ---------------------------------------------------------------------------
# Internal registration record
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class _Subscription:
    event_type: type
    handler: Callable
    priority: int
    name: str


# ---------------------------------------------------------------------------
# Event bus
# ---------------------------------------------------------------------------


class EventBus:
    """
    Priority-ordered event dispatch with error isolation.

    Two dispatch channels:

    Notification (emit):
        handler(event) -> None
        Fire-and-forget. All matching handlers run. Errors are isolated.

    Hook (emit_hook):
        handler(event) -> HookResponse | None
        First non-None response wins. Falls back to supplied default.
        Errors are isolated and treated as None (pass through).

    Both channels share a name index for unsubscription.
    Handlers run in ascending priority order (lower number = runs first).
    Dispatch matches on type(event) exactly.
    """

    def __init__(self) -> None:
        self._subscriptions: list[_Subscription] = []
        self._hook_subscriptions: list[_Subscription] = []
        self._name_index: dict[str, _Subscription] = {}

    def subscribe(
        self,
        event_type: type,
        handler: Callable,
        priority: int = 100,
        name: Optional[str] = None,
    ) -> str:
        """
        Register a handler for the given event type.

        Args:
            event_type: The event class to match (dispatched by exact type).
            handler:    Callable with signature (event) -> None.
            priority:   Execution order — lower runs first. Default 100.
            name:       Optional stable name for later unsubscription.
                        Auto-generated if not provided.

        Returns:
            The resolved subscription name.

        Raises:
            ValueError: If a named subscription with the same name is already registered.
        """
        resolved_name = name or f"_anon_{id(handler)}"
        if resolved_name in self._name_index:
            raise ValueError(f"Subscription name {resolved_name!r} is already registered.")
        sub = _Subscription(
            event_type=event_type,
            handler=handler,
            priority=priority,
            name=resolved_name,
        )
        self._subscriptions.append(sub)
        self._subscriptions.sort(key=lambda s: s.priority)
        self._name_index[resolved_name] = sub
        return resolved_name

    def subscribe_hook(
        self,
        event_type: type,
        handler: Callable,
        priority: int = 100,
        name: Optional[str] = None,
    ) -> str:
        """
        Register a hook handler for the given HookEvent type.

        Args:
            event_type: The HookEvent class to match.
            handler:    Callable with signature (event) -> HookResponse | None.
                        Return a HookResponse to claim the response.
                        Return None to pass through to the next subscriber.
            priority:   Execution order — lower runs first. Default 100.
            name:       Optional stable name for later unsubscription.

        Returns:
            The resolved subscription name.

        Raises:
            ValueError: If a named subscription with the same name is already registered.
        """
        resolved_name = name or f"_anon_hook_{id(handler)}"
        if resolved_name in self._name_index:
            raise ValueError(f"Subscription name {resolved_name!r} is already registered.")
        sub = _Subscription(
            event_type=event_type,
            handler=handler,
            priority=priority,
            name=resolved_name,
        )
        self._hook_subscriptions.append(sub)
        self._hook_subscriptions.sort(key=lambda s: s.priority)
        self._name_index[resolved_name] = sub
        return resolved_name

    def unsubscribe(self, name: str) -> bool:
        """
        Remove a named subscription from either channel.

        Returns True if found and removed, False otherwise.
        """
        sub = self._name_index.pop(name, None)
        if sub is None:
            return False
        self._subscriptions = [s for s in self._subscriptions if s.name != name]
        self._hook_subscriptions = [s for s in self._hook_subscriptions if s.name != name]
        return True

    def emit(self, event: Any) -> None:
        """
        Invoke all handlers registered for type(event), in priority order.

        Handler exceptions are caught and logged — they never crash the caller.
        """
        event_type = type(event)
        for sub in self._subscriptions:
            if sub.event_type is not event_type:
                continue
            try:
                sub.handler(event)
            except Exception:
                _log.exception(
                    "handler %r raised an exception handling %r — continuing",
                    sub.name,
                    event_type.__name__,
                )

    def emit_hook(self, event: Any, default: Any) -> Any:
        """
        Dispatch to hook subscribers for type(event), in priority order.

        Returns the first non-None HookResponse from a subscriber.
        Falls back to `default` if no subscriber responds or all return None.

        Handler exceptions are caught and logged — treated as None (pass through).
        """
        event_type = type(event)
        for sub in self._hook_subscriptions:
            if sub.event_type is not event_type:
                continue
            try:
                result = sub.handler(event)
                if result is not None:
                    return result
            except Exception:
                _log.exception(
                    "hook handler %r raised an exception handling %r — passing through",
                    sub.name,
                    event_type.__name__,
                )
        return default

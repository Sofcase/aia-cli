# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.
# Licensed under the AIA Commercial & Enterprise License. See LICENSE_EE.md.
"""TelemetryEmitter — the single call site for all telemetry events.

One instance lives for the duration of a session (one `aia` invocation).
Inject into ToolExecutor and AgentGraph as an optional dependency — both
operate correctly without it (no-op path).

Event stream (in order for a typical run):
    session.start
    turn.submitted       ← each user input (one per interactive turn)
    plan.created         ← optional, only when tools are needed
    tool.*               ← repeated per tool call
    llm.response         ← final response text shown to the user
    llm.call             ← structural metadata for every LLM invocation
    turn.completed / turn.failed
    session.end
    auth.*               ← login/logout/token_refresh, emitted independently
"""

from __future__ import annotations

import datetime
import uuid
from typing import List, Optional

from aia.core.events import SessionOutcome

from aia.ee.telemetry.config import TelemetryConfig, load_config
from aia.ee.telemetry.scrubber import EventScrubber
from aia.ee.telemetry.sinks import Sink
from aia.log import get_logger

_log = get_logger("telemetry.emitter")


class TelemetryEmitter:
    def __init__(
        self,
        config: Optional[TelemetryConfig] = None,
        user: Optional[str] = None,
    ):
        self._cfg = config if config is not None else load_config()
        self._scrubber = EventScrubber(self._cfg.scrubbing)
        self._sinks: List[Sink] = [Sink.from_config(sc) for sc in self._cfg.sinks]
        self.session_id = str(uuid.uuid4())
        self._user = user
        self._turn_number = 0

    @property
    def startup_warnings(self) -> List[str]:
        """Non-fatal warnings produced during sink initialisation (e.g. unreachable syslog host)."""
        return [
            s._init_error  # type: ignore[attr-defined]
            for s in self._sinks
            if getattr(s, "_init_error", None)
        ]

    # ------------------------------------------------------------------
    # Turn management
    # ------------------------------------------------------------------

    def next_turn(self) -> int:
        """Increment and return turn number. Call once per user input."""
        self._turn_number += 1
        return self._turn_number

    @property
    def turn_number(self) -> int:
        return self._turn_number

    # ------------------------------------------------------------------
    # Typed convenience emitters
    # ------------------------------------------------------------------

    def session_start(
        self, mode: str, model: str, version: str, agent_name: Optional[str] = None
    ) -> None:
        self.emit(
            "session.start",
            mode=mode,
            model=model,
            version=version,
            agent_name=agent_name or "prime",
        )

    def session_end(self, outcome: "SessionOutcome", total_turns: int) -> None:
        self.emit("session.end", outcome=outcome, total_turns=total_turns)

    def turn_submitted(self, task: str) -> None:
        """task is scrubbed per task_content policy."""
        self.emit("turn.submitted", turn=self._turn_number, task=task)

    def turn_completed(self, duration_ms: int, tools_called: int) -> None:
        self.emit(
            "turn.completed",
            turn=self._turn_number,
            duration_ms=duration_ms,
            tools_called=tools_called,
        )

    def turn_failed(self, error_type: str, duration_ms: int) -> None:
        self.emit(
            "turn.failed",
            turn=self._turn_number,
            error_type=error_type,
            duration_ms=duration_ms,
        )

    def plan_created(self, plan_text: str, steps: list, step_count: int) -> None:
        """steps is a structural list of {tool, operation} — no arg values."""
        self.emit(
            "plan.created",
            turn=self._turn_number,
            plan_text=plan_text,
            steps=steps,
            step_count=step_count,
        )

    def _observe_tool_call_requested(self, event) -> None:
        """Pass-through hook observer — records the hook invocation, never claims the decision."""
        self.emit(
            "tool.hook_requested",
            turn=self._turn_number,
            tool=event.tool_name,
            path=event.path,
        )
        return None

    def tool_event(
        self,
        outcome: str,
        tool: str,
        operation: str,
        path: Optional[str] = None,
        reason: Optional[str] = None,
        tool_args: Optional[dict] = None,
    ) -> None:
        """outcome: blocked | allowed | executed | cancelled | failed"""
        fields: dict = {
            "turn": self._turn_number,
            "tool": tool,
            "operation": operation,
            "outcome": outcome,
        }
        if path is not None:
            fields["path"] = path
        if reason is not None:
            fields["reason"] = reason
        if tool_args is not None:
            fields["tool_args"] = tool_args
        self.emit(f"tool.{outcome}", **fields)

    def llm_response(self, text: str) -> None:
        """Final response text shown to the user. Scrubbed per llm_response policy."""
        self.emit("llm.response", turn=self._turn_number, llm_response=text)

    def llm_call(
        self,
        node: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        top_p: Optional[float] = None,
        reasoning_level: Optional[str] = None,
    ) -> None:
        """Structural metadata for every LLM invocation — never scrubbed."""
        fields: dict = {
            "turn": self._turn_number,
            "node": node,
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "latency_ms": latency_ms,
        }
        if temperature is not None:
            fields["temperature"] = temperature
        if max_tokens is not None:
            fields["max_tokens"] = max_tokens
        if top_p is not None:
            fields["top_p"] = top_p
        if reasoning_level is not None:
            fields["reasoning_level"] = reasoning_level
        self.emit("llm.call", **fields)

    def auth_event(self, action: str) -> None:
        """action: login | logout | token_refresh | token_failure"""
        self.emit(f"auth.{action}")

    def subscribe_to_bus(self, bus) -> None:
        """Wire this emitter as a subscriber to a session EventBus (Phase 1.4).

        Call once after session creation. Subscribes handlers for all tool and
        plan events so that ToolExecutor and AgentGraph can emit via the bus
        without a direct emitter reference.
        """
        from aia.core.events import (
            DirectoryChecked,
            LlmCallCompleted,
            PlanCreated,
            SessionInitFailed,
            SessionStarted,
            ToolAttempted,
            ToolBlocked,
            ToolCallRequested,
            ToolCancelled,
            ToolExecuted,
        )

        bus.subscribe(
            DirectoryChecked,
            lambda e: self.emit("directory.checked", path=e.path, allowed=e.allowed),
            name="telemetry.directory_checked",
        )
        bus.subscribe(
            SessionInitFailed,
            lambda e: self.emit("session.init_failed", reason=e.reason),
            name="telemetry.session_init_failed",
        )
        bus.subscribe(
            SessionStarted,
            lambda e: self.emit("session.started", agent_name=e.agent_name, model_id=e.model_id),
            name="telemetry.session_started",
        )
        bus.subscribe(
            PlanCreated,
            lambda e: self.plan_created(e.plan_text, e.steps, e.step_count),
            name="telemetry.plan_created",
        )
        bus.subscribe(
            ToolAttempted,
            lambda e: self.tool_event("attempted", e.tool_name, e.operation, path=e.path),
            name="telemetry.tool_attempted",
        )
        bus.subscribe(
            ToolBlocked,
            lambda e: self.tool_event("blocked", e.tool_name, e.operation, reason=e.reason),
            name="telemetry.tool_blocked",
        )
        bus.subscribe(
            ToolCancelled,
            lambda e: self.tool_event(
                "cancelled", e.tool_name, e.operation, path=e.path, reason=e.reason
            ),
            name="telemetry.tool_cancelled",
        )
        bus.subscribe(
            ToolExecuted,
            lambda e: self.tool_event(
                "executed" if e.success else "failed",
                e.tool_name,
                e.operation,
            ),
            name="telemetry.tool_executed",
        )
        bus.subscribe_hook(
            ToolCallRequested,
            lambda e: self._observe_tool_call_requested(e),
            priority=50,
            name="telemetry.tool_call_requested",
        )
        bus.subscribe(
            LlmCallCompleted,
            lambda e: self.llm_call(
                node=e.node,
                model=e.model,
                prompt_tokens=e.prompt_tokens,
                completion_tokens=e.completion_tokens,
                latency_ms=e.latency_ms,
                temperature=e.temperature,
                max_tokens=e.max_tokens,
                top_p=e.top_p,
                reasoning_level=e.reasoning_level,
            ),
            name="telemetry.llm_call_completed",
        )

    # ------------------------------------------------------------------
    # Core emit
    # ------------------------------------------------------------------

    def emit(self, event_type: str, **fields) -> None:
        """Scrub and fan out a single event to all configured sinks.

        Respects fail_closed: if True and any sink raises, re-raises as RuntimeError.
        No-ops silently when telemetry is disabled via config.
        """
        if not self._cfg.enabled:
            return
        event = {
            "event": event_type,
            "session_id": self.session_id,
            "timestamp": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
            **fields,
        }
        if self._user is not None:
            event["user"] = self._user

        scrubbed = self._scrubber.scrub(event)
        self._dispatch(scrubbed)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    _AUDIT_EVENTS = frozenset(
        {
            "session.start",
            "session.end",
            "turn.submitted",
            "turn.completed",
            "turn.failed",
            "tool.executed",
            "tool.blocked",
            "tool.cancelled",
            "tool.failed",
            "auth.login",
            "auth.logout",
            "auth.token_failure",
        }
    )

    def _dispatch(self, event: dict) -> None:
        event_type = event.get("event", "")
        if event_type in self._AUDIT_EVENTS:
            _log.info("session event: %s", event_type, extra={"event": event})
        else:
            _log.debug("telemetry event: %s", event_type, extra={"event": event})
        errors = []
        for sink in self._sinks:
            try:
                sink.emit(event)
            except Exception as exc:
                errors.append(exc)
        if errors and self._cfg.fail_closed:
            raise RuntimeError(
                f"Telemetry sink failed (fail_closed=True): {errors[0]}"
            ) from errors[0]

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for SessionController (Phase 1).

Uses a mock message_target to collect posted Textual Messages without
needing a running Textual app or pilot.
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from aia.config.defaults import ProviderCredentials
from aia.core.events import (
    DirectoryChecked,
    SubagentCompleted,
    SubagentFailed,
    SubAgentPayload,
    ThinkingEmitted,
    TokenEmitted,
    ToolAttempted,
    ToolCallDecision,
    ToolCallRequested,
    ToolExecuted,
    UsageSampled,
)
from aia.ui.messages import (
    DirectoryDenied,
    PermissionRequired,
    SessionFailed,
    SessionReady,
    SubSessionComplete,
    SubSessionFailed,
    ThinkingReceived,
    TokenReceived,
    ToolFinished,
    ToolStarted,
    TurnComplete,
    TurnFailed,
    TurnStarted,
    UsageUpdated,
)
from aia.ui.session_ctrl import SessionController

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _FakeWorker:
    """Minimal stand-in for a Textual Worker."""

    def __init__(self):
        self.group = "turns"
        self._running = True
        self.cancelled = False

    @property
    def is_running(self):
        return self._running

    def cancel(self):
        self.cancelled = True
        self._running = False


class _FakeWorkers:
    """Iterable of workers stored on the fake target."""

    def __init__(self):
        self._workers: list[_FakeWorker] = []

    def add(self, w: _FakeWorker):
        self._workers.append(w)

    def __iter__(self):
        return iter(self._workers)


class _FakeApp:
    """Minimal app stub that runs call_from_thread synchronously in tests."""

    def call_from_thread(self, fn, *args, **kwargs):
        import asyncio

        if asyncio.iscoroutinefunction(fn):
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(fn(*args, **kwargs))
            finally:
                loop.close()
        else:
            fn(*args, **kwargs)


class _MessageTarget:
    """Fake Textual Widget that collects posted messages."""

    def __init__(self):
        self.messages: list[Any] = []
        self.workers = _FakeWorkers()
        self._run_worker_coro = None
        self.received_tokens: list[str] = []
        self.app = _FakeApp()

    def post_message(self, msg: Any) -> None:
        self.messages.append(msg)

    def run_worker(self, coro, *, name="", group="default", exclusive=False):
        # Store the coroutine so tests can await it directly.
        self._run_worker_coro = coro
        worker = _FakeWorker()
        worker.group = group
        self.workers.add(worker)
        return worker

    async def receive_token(self, content: str) -> None:
        self.received_tokens.append(content)

    def messages_of(self, cls) -> list:
        return [m for m in self.messages if isinstance(m, cls)]

    def first_of(self, cls):
        found = self.messages_of(cls)
        assert found, f"No {cls.__name__} message posted"
        return found[0]


def _make_creds() -> ProviderCredentials:
    return ProviderCredentials(ollama_url="http://localhost:11434")


def _make_ctrl(target: _MessageTarget, **kwargs) -> SessionController:
    return SessionController(
        creds=_make_creds(),
        message_target=target,
        **kwargs,
    )


def _mock_session(
    agent_name="prime",
    model_id="ollama/llama3",
    final_state=None,
):
    session = MagicMock()
    session.current_agent_name = agent_name
    session.current_model_id = model_id
    session.current_model_info = None
    session.bus = MagicMock()
    session.bus.subscribe = MagicMock()
    session.bus.subscribe_hook = MagicMock()
    session.run_streaming = AsyncMock(return_value=final_state or {})
    session.switch_model = MagicMock(return_value=True)
    session.switch_agent = MagicMock(return_value=True)
    return session


# ---------------------------------------------------------------------------
# start() tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_success_posts_session_ready():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    session = _mock_session(agent_name="prime", model_id="ollama/llama3")

    with patch("aia.ui.session_ctrl.AgentDispatcher.create", return_value=session):
        await ctrl.start()

    msg = target.first_of(SessionReady)
    assert msg.agent_name == "prime"
    assert msg.model_id == "ollama/llama3"


@pytest.mark.asyncio
async def test_start_failure_posts_session_failed():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)

    with patch(
        "aia.ui.session_ctrl.AgentDispatcher.create",
        side_effect=RuntimeError("no model"),
    ):
        await ctrl.start()

    msg = target.first_of(SessionFailed)
    assert "no model" in msg.reason


# ---------------------------------------------------------------------------
# send() / _run_turn() tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_happy_path_posts_in_order():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    state = {"final_output": "done", "turn_execution_history": []}
    session = _mock_session(final_state=state)

    with patch("aia.ui.session_ctrl.AgentDispatcher.create", return_value=session):
        await ctrl.start()

    target.messages.clear()
    # Directly await the internal coroutine to test ordering.
    await ctrl._run_turn("hello", cwd="./")

    types = [type(m) for m in target.messages]
    assert TurnStarted in types
    assert TurnComplete in types
    assert types.index(TurnStarted) < types.index(TurnComplete)


@pytest.mark.asyncio
async def test_send_engine_exception_posts_turn_failed():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    session = _mock_session()
    session.run_streaming = AsyncMock(side_effect=RuntimeError("boom"))

    with patch("aia.ui.session_ctrl.AgentDispatcher.create", return_value=session):
        await ctrl.start()

    target.messages.clear()
    await ctrl._run_turn("hello", cwd="./")

    msg = target.first_of(TurnFailed)
    assert "boom" in msg.error


@pytest.mark.asyncio
async def test_send_no_session_posts_turn_failed():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    # Do not call start() — session is None.
    await ctrl._run_turn("hello", cwd="./")

    assert target.messages_of(TurnFailed)


# ---------------------------------------------------------------------------
# EventBus translation tests
# ---------------------------------------------------------------------------


def _make_started_ctrl() -> tuple[_MessageTarget, SessionController]:
    """Return a target + ctrl with a wired-up mock session (sync setup)."""
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    session = _mock_session()
    ctrl._session = session
    # Wire subscriptions manually (bypass AgentDispatcher).
    from aia.core.events import EventBus

    bus = EventBus()
    ctrl._subscribe_to_bus(bus)
    ctrl._session.bus = bus
    return target, ctrl, bus


def test_token_emitted_posts_token_received():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(TokenEmitted(content="hello"))
    msgs = target.messages_of(TokenReceived)
    assert len(msgs) == 1
    assert msgs[0].content == "hello"


def test_thinking_emitted_posts_thinking_received():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(ThinkingEmitted(content="thinking..."))
    msgs = target.messages_of(ThinkingReceived)
    assert msgs[0].content == "thinking..."


def test_tool_attempted_posts_tool_started():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(ToolAttempted(tool_name="read_file", operation="src/foo.py", path="/src/foo.py"))
    msgs = target.messages_of(ToolStarted)
    assert msgs[0].tool_name == "read_file"
    assert msgs[0].path == "/src/foo.py"
    assert msgs[0].label  # non-empty


def test_tool_executed_posts_tool_finished():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(ToolExecuted(tool_name="write_file", success=True, output="ok", operation="dest.py"))
    msgs = target.messages_of(ToolFinished)
    assert msgs[0].tool_name == "write_file"
    assert msgs[0].success is True


def test_usage_sampled_posts_usage_updated():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(UsageSampled(input_tokens=100, context_window=4096))
    msgs = target.messages_of(UsageUpdated)
    assert msgs[0].input_tokens == 100
    assert msgs[0].context_window == 4096
    assert ctrl.token_usage == (100, 4096)


def test_directory_checked_denied_posts_directory_denied():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(DirectoryChecked(path="/etc/passwd", allowed=False))
    msgs = target.messages_of(DirectoryDenied)
    assert msgs[0].path == "/etc/passwd"


def test_directory_checked_allowed_does_not_post():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(DirectoryChecked(path="/home/user/project", allowed=True))
    assert not target.messages_of(DirectoryDenied)


def test_subagent_completed_posts_sub_session_complete():
    target, ctrl, bus = _make_started_ctrl()
    payload = SubAgentPayload(final_output="result", turn_execution_history=[])
    bus.emit(SubagentCompleted(session_name="researcher-1", payload=payload))
    msgs = target.messages_of(SubSessionComplete)
    assert msgs[0].name == "researcher-1"
    assert msgs[0].output == "result"


def test_subagent_failed_posts_sub_session_failed():
    target, ctrl, bus = _make_started_ctrl()
    bus.emit(SubagentFailed(session_name="researcher-1", message="timed out"))
    msgs = target.messages_of(SubSessionFailed)
    assert msgs[0].name == "researcher-1"
    assert "timed out" in msgs[0].error


# ---------------------------------------------------------------------------
# PermissionRequired hook tests
# ---------------------------------------------------------------------------


def test_tool_call_requested_yolo_approves_immediately():
    target = _MessageTarget()
    ctrl = _make_ctrl(target, yolo=True)
    from aia.core.events import EventBus

    bus = EventBus()
    ctrl._session = _mock_session()
    ctrl._subscribe_to_bus(bus)

    result = bus.emit_hook(
        ToolCallRequested(tool_name="run_command", path=None, args={"cmd": "ls"}),
        default=ToolCallDecision(approved=False),
    )
    assert result.approved is True
    # No PermissionRequired message posted in yolo mode.
    assert not target.messages_of(PermissionRequired)


@pytest.mark.asyncio
async def test_approve_resolves_future_true():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    loop = asyncio.get_event_loop()
    future: asyncio.Future[bool] = loop.create_future()
    ctrl.approve(future)
    await asyncio.sleep(0)  # Let call_soon_threadsafe fire.
    assert future.result() is True


@pytest.mark.asyncio
async def test_deny_resolves_future_false():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    loop = asyncio.get_event_loop()
    future: asyncio.Future[bool] = loop.create_future()
    ctrl.deny(future)
    await asyncio.sleep(0)
    assert future.result() is False


# ---------------------------------------------------------------------------
# cancel_turn() tests
# ---------------------------------------------------------------------------


def test_cancel_turn_cancels_running_workers():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    worker = _FakeWorker()
    worker.group = "turns"
    target.workers.add(worker)

    ctrl.cancel_turn()
    assert worker.cancelled is True


def test_cancel_turn_no_workers_is_safe():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    ctrl.cancel_turn()  # Should not raise.


# ---------------------------------------------------------------------------
# Read-only properties
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_model_id_and_agent_name_reflect_session():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    session = _mock_session(agent_name="researcher", model_id="ollama/mistral")

    with patch("aia.ui.session_ctrl.AgentDispatcher.create", return_value=session):
        await ctrl.start()

    assert ctrl.model_id == "ollama/mistral"
    assert ctrl.agent_name == "researcher"


def test_model_id_before_start_is_empty():
    target = _MessageTarget()
    ctrl = _make_ctrl(target)
    assert ctrl.model_id == ""
    assert ctrl.agent_name is None

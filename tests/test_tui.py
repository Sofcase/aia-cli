# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Phase 2 skeleton tests for AiaApp / Conversation.

Uses Textual's run_test() pilot. SessionController is fully mocked —
no real AgentSession or EventBus is created.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from aia.ui.messages import (
    DirectoryDenied,
    PermissionRequired,
    SessionFailed,
    SessionReady,
    ThinkingReceived,
    TokenReceived,
    ToolFinished,
    ToolStarted,
    TurnComplete,
    TurnFailed,
    TurnStarted,
    UsageUpdated,
)
from aia.ui.tui import AiaApp, ChatTextArea, Conversation
from aia.ui.widgets import (
    AgentResponse,
    ConfirmWidget,
    StatusBar,
    SystemNote,
    ThinkingBlock,
    ToolStep,
    UserMessage,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_ctrl(
    agent_name="prime",
    model_id="ollama/llama3",
    start_raises: str | None = None,
) -> MagicMock:
    """Return a mock SessionController.

    By default start() posts SessionReady to message_target.
    If start_raises is set, start() posts SessionFailed instead.
    """
    ctrl = MagicMock()
    ctrl.model_id = model_id
    ctrl.agent_name = agent_name
    ctrl.token_usage = None
    ctrl.session_name = "prime-1"
    ctrl.is_busy = False
    ctrl.workers = iter([])

    async def _start():
        if start_raises:
            ctrl._target.post_message(SessionFailed(reason=start_raises))
        else:
            ctrl._target.post_message(
                SessionReady(
                    agent_name=agent_name,
                    model_id=model_id,
                    model_info=None,
                )
            )

    ctrl.start = _start
    ctrl.shutdown = MagicMock()
    ctrl.send = MagicMock(return_value=MagicMock())
    ctrl.cancel_turn = MagicMock()
    ctrl.approve = MagicMock()
    ctrl.deny = MagicMock()
    return ctrl


def _make_app(ctrl=None) -> AiaApp:
    return AiaApp(ctrl or _make_ctrl())


# ---------------------------------------------------------------------------
# App mounts
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_app_mounts_without_error():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.query_one(Conversation)


@pytest.mark.asyncio
async def test_conversation_has_required_widgets():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        assert conv.query_one("#window")
        assert conv.query_one("#contents")
        assert conv.query_one("#status-bar")
        assert conv.query_one("#chat-input")


# ---------------------------------------------------------------------------
# SessionReady → status bar
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_session_ready_updates_status_bar():
    ctrl = _make_ctrl(agent_name="researcher", model_id="ollama/mistral")
    app = _make_app(ctrl)
    async with app.run_test() as pilot:
        await pilot.pause()
        status = app.query_one("#status-bar", StatusBar)
        assert status._state.get("model") == "ollama/mistral"
        assert status._state.get("agent") == "researcher"


# ---------------------------------------------------------------------------
# SessionFailed
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_session_failed_shows_error():
    ctrl = _make_ctrl(start_raises="no model configured")
    app = _make_app(ctrl)
    async with app.run_test() as pilot:
        await pilot.pause()
        notes = app.query(".system-note--error")
        assert notes


# ---------------------------------------------------------------------------
# Phase 3 — TurnStarted mounts UserMessage + AgentResponse
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_turn_started_mounts_user_message_and_agent_response():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        await conv.on_turn_started(TurnStarted(prompt="Hello"))
        await pilot.pause()
        assert app.query_one(UserMessage)
        assert app.query_one(AgentResponse)
        assert conv._current_response is not None


@pytest.mark.asyncio
async def test_token_received_streams_to_agent_response():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        await conv.on_turn_started(TurnStarted(prompt="Hi"))
        await pilot.pause()
        await conv.on_token_received(TokenReceived(content="Hello"))
        await pilot.pause()
        # AgentResponse is mounted and _current_response is set
        assert conv._current_response is not None
        assert app.query_one(AgentResponse)


@pytest.mark.asyncio
async def test_turn_complete_finishes_stream_and_resets():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        await conv.on_turn_started(TurnStarted(prompt="Hi"))
        await pilot.pause()
        assert conv._current_response is not None
        await conv.on_turn_complete(TurnComplete(final_output="done", steps=[]))
        await pilot.pause()
        assert conv._current_response is None
        assert conv.turn is None


# ---------------------------------------------------------------------------
# Phase 3 — ThinkingBlock
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_thinking_received_mounts_thinking_block():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        await conv.on_turn_started(TurnStarted(prompt="Think"))
        await pilot.pause()
        await conv.on_thinking_received(ThinkingReceived(content="reasoning…"))
        await pilot.pause()
        assert app.query_one(ThinkingBlock)
        assert conv._current_thinking is not None


# ---------------------------------------------------------------------------
# Phase 3 — ToolStep
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tool_started_mounts_tool_step():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        await conv.on_tool_started(ToolStarted(tool_name="bash", path=None, label="Run tests"))
        await pilot.pause()
        assert app.query_one(ToolStep)
        assert conv._current_tool is not None


@pytest.mark.asyncio
async def test_tool_finished_updates_glyph():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        await conv.on_tool_started(ToolStarted(tool_name="bash", path=None, label="Run tests"))
        await pilot.pause()
        await conv.on_tool_finished(ToolFinished(tool_name="bash", label="Run tests", success=True))
        await pilot.pause()
        assert len(app.query(ToolStep)) == 0
        notes = app.query(SystemNote)
        assert any("Run tests" in str(n.render()) for n in notes)
        assert conv._current_tool is None


# ---------------------------------------------------------------------------
# Phase 3 — ConfirmWidget
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_permission_required_mounts_confirm_widget():
    import asyncio

    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        loop = asyncio.get_event_loop()
        future: asyncio.Future[bool] = loop.create_future()
        await conv.on_permission_required(
            PermissionRequired(tool_name="bash", path="/tmp", args={}, future=future)
        )
        await pilot.pause()
        assert app.query_one(ConfirmWidget)
        # Clean up the future to avoid warnings
        if not future.done():
            future.set_result(False)


@pytest.mark.asyncio
async def test_confirm_widget_approve_calls_ctrl():
    import asyncio

    ctrl = _make_ctrl()
    app = _make_app(ctrl)
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        loop = asyncio.get_event_loop()
        future: asyncio.Future[bool] = loop.create_future()
        await conv.on_permission_required(
            PermissionRequired(tool_name="bash", path="/tmp", args={}, future=future)
        )
        await pilot.pause()
        widget = app.query_one(ConfirmWidget)
        widget.action_approve()
        await pilot.pause()
        ctrl.approve.assert_called_once_with(future)
        assert not app.query(ConfirmWidget)  # widget removed
        if not future.done():
            future.set_result(False)


@pytest.mark.asyncio
async def test_confirm_widget_deny_calls_ctrl():
    import asyncio

    ctrl = _make_ctrl()
    app = _make_app(ctrl)
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        loop = asyncio.get_event_loop()
        future: asyncio.Future[bool] = loop.create_future()
        await conv.on_permission_required(
            PermissionRequired(tool_name="bash", path="/tmp", args={}, future=future)
        )
        await pilot.pause()
        widget = app.query_one(ConfirmWidget)
        widget.action_deny()
        await pilot.pause()
        ctrl.deny.assert_called_once_with(future)
        assert not app.query(ConfirmWidget)  # widget removed
        if not future.done():
            future.set_result(False)


# ---------------------------------------------------------------------------
# Phase 3 — Escape binding
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_escape_cancels_turn_when_agent_running():
    ctrl = _make_ctrl()
    app = _make_app(ctrl)
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        conv.turn = "agent"
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        ctrl.cancel_turn.assert_called_once()


@pytest.mark.asyncio
async def test_escape_noop_when_idle():
    ctrl = _make_ctrl()
    app = _make_app(ctrl)
    async with app.run_test() as pilot:
        await pilot.pause()
        # turn is None (idle) — pressing escape should NOT call cancel_turn
        await pilot.press("escape")
        await pilot.pause()
        ctrl.cancel_turn.assert_not_called()


# ---------------------------------------------------------------------------
# Phase 3 — UsageUpdated and DirectoryDenied
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_usage_updated_reflects_in_status_bar():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        conv.on_usage_updated(UsageUpdated(input_tokens=512, context_window=8192))
        await pilot.pause()
        status = app.query_one("#status-bar", StatusBar)
        assert status._state.get("tokens") == "512/8192"


@pytest.mark.asyncio
async def test_directory_denied_mounts_error_note():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        conv.on_directory_denied(DirectoryDenied(path="/secret"))
        await pilot.pause()
        notes = app.query(".system-note--error")
        assert notes


# ---------------------------------------------------------------------------
# Phase 3 — SystemNote standalone
# ---------------------------------------------------------------------------


def test_system_note_info_glyph():
    note = SystemNote("hello", severity="info")
    assert "ℹ" in str(note.render())


def test_system_note_error_glyph():
    note = SystemNote("boom", severity="error")
    assert "✖" in str(note.render())


def test_system_note_success_glyph():
    note = SystemNote("ok", severity="success")
    assert "✓" in str(note.render())


# ---------------------------------------------------------------------------
# TokenReceived → output area non-empty
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_token_received_populates_output():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        # Phase 3: TurnStarted must precede TokenReceived to create AgentResponse.
        await conv.on_turn_started(TurnStarted(prompt="hi"))
        await pilot.pause()
        await conv.on_token_received(TokenReceived(content="Hello, world!"))
        await pilot.pause()
        contents = app.query_one("#contents")
        assert contents.children  # at least one child mounted


# ---------------------------------------------------------------------------
# TurnComplete → input re-enabled, turn == None
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_turn_complete_re_enables_input():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        # Simulate a running turn.
        conv.turn = "agent"
        await pilot.pause()
        chat = app.query_one("#chat-input", ChatTextArea)
        assert chat.disabled

        # Complete the turn.
        await conv.on_turn_complete(TurnComplete(final_output="done", steps=[]))
        await pilot.pause()
        assert conv.turn is None
        assert not chat.disabled


@pytest.mark.asyncio
async def test_turn_failed_re_enables_input():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        conv = app.query_one(Conversation)
        conv.turn = "agent"
        await pilot.pause()

        await conv.on_turn_failed(TurnFailed(error="boom"))
        await pilot.pause()
        assert conv.turn is None
        assert not app.query_one("#chat-input", ChatTextArea).disabled


# ---------------------------------------------------------------------------
# Ctrl+D exits
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ctrl_d_exits_app():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("ctrl+d")
        # After pressing Ctrl+D the app should exit the run_test context
        # without raising — nothing more to assert here.


# ---------------------------------------------------------------------------
# ChatTextArea.Submitted fires on Enter
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_chat_textarea_enter_posts_submitted():
    app = _make_app()

    async with app.run_test() as pilot:
        await pilot.pause()
        chat = app.query_one("#chat-input", ChatTextArea)
        chat.focus()
        # insert() is the sync API for setting text in TextArea.
        chat.insert("hello")
        await pilot.press("enter")
        await pilot.pause()

        # ctrl.send should have been called via on_chat_submitted.
        ctrl = app._ctrl
        assert ctrl.send.called


@pytest.mark.asyncio
async def test_chat_textarea_shift_enter_does_not_submit():
    app = _make_app()
    async with app.run_test() as pilot:
        await pilot.pause()
        chat = app.query_one("#chat-input", ChatTextArea)
        chat.focus()
        chat.insert("line one")
        await pilot.press("shift+enter")
        await pilot.pause()
        # shift+enter inserts a newline and must NOT trigger submit.
        assert "\n" in chat.text
        ctrl = app._ctrl
        assert not ctrl.send.called

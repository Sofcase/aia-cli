# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for core/events.py — EventBus and typed events."""

import pytest

from aia.core.events import (
    EventBus,
    InfoEmitted,
    SubagentCompleted,
    SubagentFailed,
    ThinkingEmitted,
    TokenEmitted,
    ToolAttempted,
    ToolBlocked,
    ToolCallDecision,
    ToolCallRequested,
    ToolExecuted,
    UsageSampled,
)

# ---------------------------------------------------------------------------
# Basic dispatch
# ---------------------------------------------------------------------------


def test_subscribe_and_emit_single_handler():
    bus = EventBus()
    calls = []
    bus.subscribe(TokenEmitted, lambda e: calls.append(e.content))
    bus.emit(TokenEmitted(content="hello"))
    assert calls == ["hello"]


def test_emit_does_not_call_handler_for_other_event_type():
    bus = EventBus()
    calls = []
    bus.subscribe(ThinkingEmitted, lambda e: calls.append(1))
    bus.emit(TokenEmitted(content="hi"))
    assert calls == []


def test_multiple_handlers_same_event_type():
    bus = EventBus()
    order = []
    bus.subscribe(TokenEmitted, lambda e: order.append("a"))
    bus.subscribe(TokenEmitted, lambda e: order.append("b"))
    bus.emit(TokenEmitted(content="x"))
    assert order == ["a", "b"]


# ---------------------------------------------------------------------------
# Priority ordering
# ---------------------------------------------------------------------------


def test_handlers_run_in_priority_order():
    bus = EventBus()
    order = []
    bus.subscribe(TokenEmitted, lambda e: order.append("low"), priority=200)
    bus.subscribe(TokenEmitted, lambda e: order.append("high"), priority=10)
    bus.emit(TokenEmitted(content="x"))
    assert order == ["high", "low"]


def test_default_priority_equal_ordered_by_registration():
    bus = EventBus()
    order = []
    bus.subscribe(TokenEmitted, lambda e: order.append("first"))
    bus.subscribe(TokenEmitted, lambda e: order.append("second"))
    bus.emit(TokenEmitted(content="x"))
    assert order == ["first", "second"]


# ---------------------------------------------------------------------------
# Named subscribe / unsubscribe
# ---------------------------------------------------------------------------


def test_subscribe_with_name_and_unsubscribe():
    bus = EventBus()
    calls = []
    bus.subscribe(TokenEmitted, lambda e: calls.append(1), name="my.handler")
    bus.unsubscribe("my.handler")
    bus.emit(TokenEmitted(content="x"))
    assert calls == []


def test_unsubscribe_returns_true_when_found():
    bus = EventBus()
    bus.subscribe(TokenEmitted, lambda e: None, name="x")
    assert bus.unsubscribe("x") is True


def test_unsubscribe_returns_false_when_not_found():
    bus = EventBus()
    assert bus.unsubscribe("nonexistent") is False


def test_subscribe_duplicate_name_raises():
    bus = EventBus()
    bus.subscribe(TokenEmitted, lambda e: None, name="dup")
    with pytest.raises(ValueError, match="dup"):
        bus.subscribe(TokenEmitted, lambda e: None, name="dup")


# ---------------------------------------------------------------------------
# Error isolation
# ---------------------------------------------------------------------------


def test_handler_exception_does_not_prevent_other_handlers():
    bus = EventBus()
    calls = []
    bus.subscribe(TokenEmitted, lambda e: (_ for _ in ()).throw(RuntimeError("boom")))
    bus.subscribe(TokenEmitted, lambda e: calls.append("ok"))
    bus.emit(TokenEmitted(content="x"))
    assert calls == ["ok"]


# ---------------------------------------------------------------------------
# Subscriber spy pattern
# ---------------------------------------------------------------------------


def test_usage_sampled_event_captured_by_spy():
    bus = EventBus()
    captured = []
    bus.subscribe(UsageSampled, lambda e: captured.append((e.input_tokens, e.context_window)))
    bus.emit(UsageSampled(input_tokens=10, context_window=128000))
    assert captured == [(10, 128000)]


# ---------------------------------------------------------------------------
# All event types are importable and constructible
# ---------------------------------------------------------------------------


def test_all_event_types_constructible():
    TokenEmitted(content="a")
    ThinkingEmitted(content="b")
    ToolAttempted(tool_name="t", operation="write", path="/x")
    ToolBlocked(tool_name="t", reason="outside scope")
    ToolExecuted(tool_name="t", success=True, output="ok")
    UsageSampled(input_tokens=5, context_window=4096)
    SubagentCompleted(session_name="s", payload=None)
    SubagentFailed(session_name="s", message="err")
    ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    ToolCallDecision(approved=True)
    ToolCallDecision(approved=False, reason="blocked by policy")


# ---------------------------------------------------------------------------
# Hook system — subscribe_hook / emit_hook
# ---------------------------------------------------------------------------


def test_emit_hook_returns_default_when_no_subscribers():
    bus = EventBus()
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is False


def test_emit_hook_returns_first_non_none_response():
    bus = EventBus()

    def _approve(e: ToolCallRequested) -> ToolCallDecision:
        return ToolCallDecision(approved=True)

    bus.subscribe_hook(ToolCallRequested, _approve)
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is True


def test_emit_hook_skips_none_responses_and_uses_next():
    bus = EventBus()

    def _pass_through(e: ToolCallRequested):
        return None

    def _deny(e: ToolCallRequested) -> ToolCallDecision:
        return ToolCallDecision(approved=False, reason="denied by second handler")

    bus.subscribe_hook(ToolCallRequested, _pass_through, priority=10)
    bus.subscribe_hook(ToolCallRequested, _deny, priority=20)
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is False
    assert result.reason == "denied by second handler"


def test_emit_hook_priority_first_responder_wins():
    bus = EventBus()
    order = []

    def _high(e: ToolCallRequested) -> ToolCallDecision:
        order.append("high")
        return ToolCallDecision(approved=True)

    def _low(e: ToolCallRequested) -> ToolCallDecision:
        order.append("low")
        return ToolCallDecision(approved=False)

    bus.subscribe_hook(ToolCallRequested, _high, priority=10)
    bus.subscribe_hook(ToolCallRequested, _low, priority=200)
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is True
    assert order == ["high"]  # low-priority handler never reached


def test_emit_hook_handler_exception_passes_through_to_next():
    bus = EventBus()

    def _raises(e: ToolCallRequested):
        raise RuntimeError("unexpected failure")

    def _fallback(e: ToolCallRequested) -> ToolCallDecision:
        return ToolCallDecision(approved=True)

    bus.subscribe_hook(ToolCallRequested, _raises, priority=10)
    bus.subscribe_hook(ToolCallRequested, _fallback, priority=20)
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is True


def test_emit_hook_fail_safe_default_when_all_raise():
    bus = EventBus()

    def _raises(e: ToolCallRequested):
        raise RuntimeError("boom")

    bus.subscribe_hook(ToolCallRequested, _raises)
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is False


def test_subscribe_hook_duplicate_name_raises():
    bus = EventBus()
    bus.subscribe_hook(ToolCallRequested, lambda e: None, name="guard")
    with pytest.raises(ValueError, match="guard"):
        bus.subscribe_hook(ToolCallRequested, lambda e: None, name="guard")


def test_unsubscribe_removes_hook_handler():
    bus = EventBus()

    def _approve(e: ToolCallRequested) -> ToolCallDecision:
        return ToolCallDecision(approved=True)

    bus.subscribe_hook(ToolCallRequested, _approve, name="hook.approve")
    bus.unsubscribe("hook.approve")
    event = ToolCallRequested(tool_name="write_file", path="/tmp/x", args={})
    result = bus.emit_hook(event, default=ToolCallDecision(approved=False))
    assert result.approved is False


def test_hook_channel_does_not_affect_notification_channel():
    """emit() must not call hook handlers; emit_hook() must not call notify handlers."""
    bus = EventBus()
    notify_calls = []
    hook_calls = []

    bus.subscribe(TokenEmitted, lambda e: notify_calls.append("notify"))
    bus.subscribe_hook(
        ToolCallRequested, lambda e: hook_calls.append("hook") or ToolCallDecision(approved=True)
    )

    bus.emit(TokenEmitted(content="x"))
    bus.emit_hook(
        ToolCallRequested(tool_name="t", path=None, args={}),
        default=ToolCallDecision(approved=False),
    )

    assert notify_calls == ["notify"]
    assert hook_calls == ["hook"]


def test_tool_call_requested_passes_args_to_handler():
    bus = EventBus()
    captured = []

    def _handler(e: ToolCallRequested) -> ToolCallDecision:
        captured.append((e.tool_name, e.path, e.args))
        return ToolCallDecision(approved=True)

    bus.subscribe_hook(ToolCallRequested, _handler)
    bus.emit_hook(
        ToolCallRequested(tool_name="write_file", path="/tmp/x", args={"content": "hi"}),
        default=ToolCallDecision(approved=False),
    )
    assert captured == [("write_file", "/tmp/x", {"content": "hi"})]
    InfoEmitted(message="hello")

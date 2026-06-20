# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for core/session_manager.py — SessionManager."""

import threading
from unittest.mock import MagicMock

from aia.core.events import InfoEmitted, SubAgentPayload, SubagentCompleted, SubagentFailed
from aia.core.session_manager import SessionEntry, SessionManager


def _mock_session(agent_name: str = "prime", model_id: str = "mock-model"):
    session = MagicMock()
    session.current_agent_name = agent_name
    session.current_model_id = model_id
    session.current_model_info = None
    return session


# ---------------------------------------------------------------------------
# SessionEntry
# ---------------------------------------------------------------------------


def test_entry_not_running_by_default():
    entry = SessionEntry(name="test", session=_mock_session(), agent_slug=None)
    assert entry.is_running is False


def test_entry_set_running():
    entry = SessionEntry(name="test", session=_mock_session(), agent_slug=None)
    entry.set_running(True)
    assert entry.is_running is True
    entry.set_running(False)
    assert entry.is_running is False


def test_entry_running_is_thread_safe():
    entry = SessionEntry(name="test", session=_mock_session(), agent_slug=None)
    results = []

    def toggle():
        for _ in range(100):
            entry.set_running(True)
            entry.set_running(False)
        results.append(entry.is_running)

    threads = [threading.Thread(target=toggle) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    # No assertion on value — just assert no exception and both states reachable
    assert len(results) == 4


# ---------------------------------------------------------------------------
# SessionManager — creation
# ---------------------------------------------------------------------------


def test_create_main_registers_session():
    mgr = SessionManager()
    session = _mock_session("prime")
    name = mgr.create_main(session)
    assert name == "prime-1"
    assert len(mgr.all_entries()) == 1


def test_create_main_sets_foreground():
    mgr = SessionManager()
    session = _mock_session("prime")
    name = mgr.create_main(session)
    assert mgr.foreground_name == name


def test_create_main_uses_agent_name_from_session():
    mgr = SessionManager()
    session = _mock_session("researcher")
    name = mgr.create_main(session)
    assert name == "researcher-1"


def test_create_main_with_explicit_slug_overrides_session_name():
    mgr = SessionManager()
    session = _mock_session("something-else")
    name = mgr.create_main(session, agent_slug="writer")
    assert name == "writer-1"


def test_create_sub_increments_counter():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    s1 = _mock_session("researcher")
    s2 = _mock_session("researcher")
    n1 = mgr.create_sub("researcher", s1)
    n2 = mgr.create_sub("researcher", s2)
    assert n1 == "researcher-1"
    assert n2 == "researcher-2"


def test_create_sub_different_agents_independent_counters():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    mgr.create_sub("researcher", _mock_session())
    mgr.create_sub("writer", _mock_session())
    mgr.create_sub("researcher", _mock_session())
    names = [e.name for e in mgr.all_entries()]
    assert "researcher-1" in names
    assert "writer-1" in names
    assert "researcher-2" in names


def test_create_sub_does_not_change_foreground():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    main_name = mgr.foreground_name
    mgr.create_sub("researcher", _mock_session())
    assert mgr.foreground_name == main_name


# ---------------------------------------------------------------------------
# SessionManager — navigation
# ---------------------------------------------------------------------------


def test_switch_changes_foreground():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    sub_name = mgr.create_sub("researcher", _mock_session())
    assert mgr.switch(sub_name) is True
    assert mgr.foreground_name == sub_name


def test_switch_unknown_name_returns_false():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    assert mgr.switch("nonexistent") is False


def test_switch_unknown_name_does_not_change_foreground():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    original = mgr.foreground_name
    mgr.switch("nonexistent")
    assert mgr.foreground_name == original


# ---------------------------------------------------------------------------
# SessionManager — close
# ---------------------------------------------------------------------------


def test_close_non_foreground_session():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    sub_name = mgr.create_sub("researcher", _mock_session())
    assert mgr.close(sub_name) is True
    assert all(e.name != sub_name for e in mgr.all_entries())


def test_close_foreground_session_returns_false():
    mgr = SessionManager()
    main_name = mgr.create_main(_mock_session())
    assert mgr.close(main_name) is False
    assert any(e.name == main_name for e in mgr.all_entries())


def test_close_unknown_session_returns_false():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    assert mgr.close("nonexistent") is False


def test_close_reduces_entry_count():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    sub_name = mgr.create_sub("researcher", _mock_session())
    assert len(mgr.all_entries()) == 2
    mgr.close(sub_name)
    assert len(mgr.all_entries()) == 1


# ---------------------------------------------------------------------------
# SessionManager — foreground_session / foreground_entry
# ---------------------------------------------------------------------------


def test_foreground_session_returns_correct_session():
    mgr = SessionManager()
    s = _mock_session()
    mgr.create_main(s)
    assert mgr.foreground_session is s


def test_foreground_entry_returns_entry():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    entry = mgr.foreground_entry
    assert entry is not None
    assert entry.name == mgr.foreground_name


# ---------------------------------------------------------------------------
# SessionManager — rename
# ---------------------------------------------------------------------------


def test_rename_foreground_session():
    mgr = SessionManager()
    mgr.create_main(_mock_session("prime"))
    ok, err = mgr.rename("my-chat")
    assert ok is True
    assert err == ""
    assert mgr.foreground_name == "my-chat"


def test_rename_reflected_in_all_entries():
    mgr = SessionManager()
    mgr.create_main(_mock_session("prime"))
    mgr.rename("my-chat")
    names = [e.name for e in mgr.all_entries()]
    assert "my-chat" in names
    assert "prime-1" not in names


def test_rename_rejects_duplicate_name():
    mgr = SessionManager()
    mgr.create_main(_mock_session("prime"))
    sub_name = mgr.create_sub("researcher", _mock_session())
    ok, err = mgr.rename(sub_name)
    assert ok is False
    assert sub_name in err


def test_rename_allows_same_name():
    mgr = SessionManager()
    mgr.create_main(_mock_session("prime"))
    current = mgr.foreground_name
    ok, err = mgr.rename(current)
    assert ok is True
    assert mgr.foreground_name == current


def test_rename_does_not_affect_other_sessions():
    mgr = SessionManager()
    mgr.create_main(_mock_session("prime"))
    sub_name = mgr.create_sub("researcher", _mock_session())
    mgr.rename("new-main")
    names = [e.name for e in mgr.all_entries()]
    assert sub_name in names


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# SessionManager — all_entries order
# ---------------------------------------------------------------------------


def test_all_entries_preserves_creation_order():
    mgr = SessionManager()
    mgr.create_main(_mock_session())
    mgr.create_sub("alpha", _mock_session())
    mgr.create_sub("beta", _mock_session())
    names = [e.name for e in mgr.all_entries()]
    assert names.index("prime-1") < names.index("alpha-1")
    assert names.index("alpha-1") < names.index("beta-1")


# ---------------------------------------------------------------------------
# SessionManager — bus event queue
# ---------------------------------------------------------------------------


def test_post_bus_event_and_drain():
    mgr = SessionManager()
    ev = SubagentCompleted(session_name="researcher-1", payload=None)
    mgr.post_bus_event(ev)
    events = mgr.drain_bus_events()
    assert len(events) == 1
    assert events[0] is ev


def test_drain_bus_events_empty_returns_empty():
    mgr = SessionManager()
    assert mgr.drain_bus_events() == []


def test_drain_bus_events_clears_queue():
    mgr = SessionManager()
    mgr.post_bus_event(InfoEmitted(message="hi"))
    mgr.drain_bus_events()
    assert mgr.drain_bus_events() == []


def test_post_bus_event_subagent_completed_payload():
    mgr = SessionManager()
    payload = SubAgentPayload(final_output="done", turn_execution_history=[])
    ev = SubagentCompleted(session_name="researcher-1", payload=payload)
    mgr.post_bus_event(ev)
    events = mgr.drain_bus_events()
    assert isinstance(events[0], SubagentCompleted)
    assert events[0].payload.final_output == "done"


def test_post_bus_event_multiple_queued():
    mgr = SessionManager()
    mgr.post_bus_event(InfoEmitted(message="a"))
    mgr.post_bus_event(SubagentCompleted(session_name="s-1", payload=None))
    mgr.post_bus_event(SubagentFailed(session_name="s-2", message="err"))
    events = mgr.drain_bus_events()
    assert len(events) == 3
    assert isinstance(events[0], InfoEmitted)
    assert isinstance(events[1], SubagentCompleted)
    assert isinstance(events[2], SubagentFailed)


def test_has_pending_bus_events():
    mgr = SessionManager()
    assert not mgr.has_pending_bus_events()
    mgr.post_bus_event(InfoEmitted(message="ping"))
    assert mgr.has_pending_bus_events()
    mgr.drain_bus_events()
    assert not mgr.has_pending_bus_events()


def test_post_bus_event_thread_safe():
    mgr = SessionManager()

    def post():
        for i in range(50):
            mgr.post_bus_event(InfoEmitted(message=f"msg-{i}"))

    threads = [threading.Thread(target=post) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    all_events = mgr.drain_bus_events()
    assert len(all_events) == 200


def test_sub_agent_payload_fields():
    history = [{"tool": "read", "path": "/x"}]
    p = SubAgentPayload(final_output="result text", turn_execution_history=history)
    assert p.final_output == "result text"
    assert p.turn_execution_history is history

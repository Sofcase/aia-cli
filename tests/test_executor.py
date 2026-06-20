# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for the ToolExecutor harness."""

import pytest
from aia.core.executors import ToolExecutor
from aia.core.security import SecurityManager
from aia.context.schema import AgentConfig


@pytest.fixture
def config():
    return AgentConfig(
        allowed_tools=["read", "write", "list_directory"],
    )


@pytest.fixture
def executor(config):
    security = SecurityManager(config)
    return ToolExecutor(security, config)


def test_unknown_tool_is_blocked(executor):
    result = executor.dispatch({"id": "1", "name": "not_a_tool", "args": {}})
    assert result["success"] is False
    assert "Unknown tool" in result["output"]


def test_restricted_path_is_blocked(executor):
    result = executor.dispatch({"id": "2", "name": "read", "args": {"path": "/etc/passwd"}})
    assert result["success"] is False
    assert result["output"].startswith("Blocked:")


def test_disallowed_category_is_blocked(config):
    config.allowed_tools = []
    security = SecurityManager(config)
    ex = ToolExecutor(security, config)
    result = ex.dispatch({"id": "3", "name": "read", "args": {"path": "./README.md"}})
    assert result["success"] is False


def test_allowed_tool_succeeds(executor):
    result = executor.dispatch({"id": "4", "name": "list_directory", "args": {"path": "./"}})
    assert result["success"] is True
    assert result["output"]


def test_execute_node_dispatches_first_call_and_shrinks_pending(tmp_path):
    """_execute_node must dispatch exactly the first pending call and return the rest."""
    from unittest.mock import MagicMock, patch

    from aia.core.engine._graph import AgentGraph, AgentSpec
    from aia.context.schema import AgentConfig

    config = AgentConfig(
        allowed_tools=["read", "write", "list_directory"],
    )
    router = MagicMock()
    fake_model = MagicMock()
    router.get_current_model.return_value = fake_model
    fake_model.bind_tools.return_value = fake_model
    graph = AgentGraph(router, AgentSpec(config=config))

    state = {
        "task": "test",
        "plan": None,
        "plan_steps": [],
        "plan_approved": False,
        "current_step": 0,
        "execution_history": [],
        "directory_scope": str(tmp_path) + "/",
        "agent_context": "",
        "session_checkpoint_id": None,
        "current_model": "test-model",
        "final_output": None,
        "error": None,
        "messages": [],
        "pending_tool_calls": [
            {"id": "t1", "name": "list_directory", "args": {"path": "."}},
            {"id": "t2", "name": "list_directory", "args": {"path": "."}},
            {"id": "t3", "name": "list_directory", "args": {"path": "."}},
        ],
        "tool_results": [],
    }

    fake_result = {
        "tool_call_id": "t1",
        "name": "list_directory",
        "output": "ok",
        "success": True,
    }

    with patch("aia.core.executors.ToolExecutor") as mock_cls:
        mock_instance = MagicMock()
        mock_cls.return_value = mock_instance
        mock_instance.dispatch.return_value = fake_result
        delta = graph._execute_node(state)

    # Exactly one call was dispatched
    mock_instance.dispatch.assert_called_once_with(state["pending_tool_calls"][0])

    # Remaining list shrinks by exactly 1
    assert len(delta["pending_tool_calls"]) == 2
    assert delta["pending_tool_calls"][0]["id"] == "t2"

    # Result and history are captured
    assert len(delta["tool_results"]) == 1
    assert delta["tool_results"][0]["success"] is True
    assert len(delta["execution_history"]) == 1

    # A native ToolMessage is written into messages for conversation fidelity
    from langchain_core.messages import ToolMessage as LCToolMessage

    assert len(delta["messages"]) == 1
    assert isinstance(delta["messages"][0], LCToolMessage)
    assert delta["messages"][0].tool_call_id == "t1"


def test_execute_node_without_pending_returns_direct_final_output():
    """No-tool turns should return the planner response as final output."""
    from unittest.mock import MagicMock

    from aia.core.engine._graph import AgentGraph, AgentSpec
    from aia.context.schema import AgentConfig

    config = AgentConfig(allowed_tools=["read", "write", "list_directory"])
    router = MagicMock()
    fake_model = MagicMock()
    router.get_current_model.return_value = fake_model
    fake_model.bind_tools.return_value = fake_model
    graph = AgentGraph(router, AgentSpec(config=config))

    delta = graph._execute_node(
        {
            "pending_tool_calls": [],
            "plan": "Done without tools",
        }
    )

    assert delta["final_output"] == "Done without tools"


def test_reflect_node_returns_empty_when_no_final_output():
    """reflect_node defers routing decisions to _should_continue; it never sets final_output."""
    from unittest.mock import MagicMock

    from aia.core.engine._graph import AgentGraph, AgentSpec
    from aia.context.schema import AgentConfig
    from aia.core.models import ExecutionStep

    config = AgentConfig(allowed_tools=["read", "write", "list_directory"])
    router = MagicMock()
    fake_model = MagicMock()
    router.get_current_model.return_value = fake_model
    fake_model.bind_tools.return_value = fake_model
    graph = AgentGraph(router, AgentSpec(config=config))

    delta = graph._reflect_node(
        {
            "current_step": 1,
            "plan_steps": [{"step": 1, "description": "read", "type": "read"}],
            "pending_tool_calls": [],
            "execution_history": [
                ExecutionStep(
                    step_number=1,
                    action="read",
                    tool="read",
                    input_params={"path": "./README.md"},
                    output="README contents",
                    success=True,
                )
            ],
            "final_output": None,
        }
    )

    # reflect no longer sets final_output; _should_continue routes back to plan instead
    assert delta == {}


# ---------------------------------------------------------------------------
# Fix 1.1 — copy_file destination is policy-checked
# ---------------------------------------------------------------------------


def test_copy_destination_outside_scope_is_blocked(tmp_path):
    """Destination path must be scope-validated independently of source."""
    config = AgentConfig(allowed_tools=["copy"])
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)

    src = tmp_path / "source.txt"
    src.write_text("hello")
    outside_dst = tmp_path.parent / "escaped_destination.txt"

    result = ex.dispatch(
        {
            "id": "f1",
            "name": "copy",
            "args": {"source": str(src), "destination": str(outside_dst)},
        }
    )

    assert result["success"] is False
    assert "outside directory scope" in result["output"].lower()
    assert not outside_dst.exists()


def test_copy_source_outside_scope_is_blocked(tmp_path):
    """Source path that is outside scope should also be blocked."""
    config = AgentConfig(allowed_tools=["copy"])
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)

    outside_src = tmp_path.parent / "outside_source.txt"
    outside_src.write_text("secret")
    dst = tmp_path / "destination.txt"

    result = ex.dispatch(
        {
            "id": "f2",
            "name": "copy",
            "args": {"source": str(outside_src), "destination": str(dst)},
        }
    )

    assert result["success"] is False
    assert not dst.exists()


def test_copy_both_paths_in_scope_succeeds(tmp_path):
    """When both paths are in scope the copy should proceed after confirmation."""
    from aia.core.tools import TOOL_REGISTRY
    from aia.core.events import ToolCallDecision, ToolCallRequested

    config = AgentConfig(allowed_tools=["copy"])
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)

    # Subscribe a hook handler that approves all confirm=True tool call requests
    def _approve(event: ToolCallRequested) -> ToolCallDecision:
        tool_def = TOOL_REGISTRY.get(event.tool_name)
        if tool_def and tool_def.confirm:
            return ToolCallDecision(approved=True)
        return ToolCallDecision(approved=True)

    ex._bus.subscribe_hook(ToolCallRequested, _approve, name="test.confirm")

    src = tmp_path / "src.txt"
    src.write_text("data")
    dst = tmp_path / "dst.txt"

    result = ex.dispatch(
        {
            "id": "f3",
            "name": "copy",
            "args": {"source": str(src), "destination": str(dst)},
        }
    )

    assert result["success"] is True
    assert dst.read_text() == "data"


# ---------------------------------------------------------------------------
# Fix 1.2 — default path arguments are validated even when arg is omitted
# ---------------------------------------------------------------------------


def test_glob_without_path_arg_is_blocked_outside_scope(tmp_path):
    """glob's default path='/' must be caught by scope validation when path is omitted."""
    config = AgentConfig(allowed_tools=["glob"])
    security = SecurityManager(config, directory_scope=str(tmp_path))
    ex = ToolExecutor(security, config)

    result = ex.dispatch({"id": "f4", "name": "glob", "args": {"pattern": "*.py"}})

    assert result["success"] is False
    assert "Blocked:" in result["output"]


def test_glob_with_explicit_in_scope_path_is_allowed(tmp_path):
    """When path is explicitly set within scope, glob should not be blocked by validation."""
    (tmp_path / "a.py").write_text("x")
    config = AgentConfig(allowed_tools=["glob"])
    security = SecurityManager(config, directory_scope=str(tmp_path))
    ex = ToolExecutor(security, config)

    result = ex.dispatch(
        {"id": "f5", "name": "glob", "args": {"pattern": "*.py", "path": str(tmp_path)}}
    )

    assert result["success"] is True


# ---------------------------------------------------------------------------
# Fix 2.2 — invalid model override raises rather than silently falling back
# ---------------------------------------------------------------------------


def test_invalid_model_override_raises_at_session_creation():
    """Supplying an unknown model_id must raise ValueError, not silently fall back."""
    from unittest.mock import MagicMock, patch
    from aia.core.session import AgentSession
    from aia.config.defaults import ProviderCredentials

    creds = ProviderCredentials(google_key="fake-key")

    with patch("aia.core.session.ModelRouter") as MockRouter:
        instance = MagicMock()
        MockRouter.return_value = instance
        instance.set_current_model.return_value = False  # simulate unknown model

        import pytest

        with pytest.raises(ValueError, match="not available"):
            AgentSession(creds, model_id="nonexistent-model")

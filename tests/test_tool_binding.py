# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for tool-binding failure detection — ToolUnsupportedError."""

from unittest.mock import MagicMock

import pytest

from aia.config.defaults import ProviderCredentials
from aia.context.schema import AgentConfig
from aia.core.engine.langgraph import LangGraphEngine
from aia.core.events import EventBus
from aia.core.exceptions import ToolUnsupportedError

# ---------------------------------------------------------------------------
# ToolUnsupportedError
# ---------------------------------------------------------------------------


def test_tool_unsupported_error_carries_model_id():
    err = ToolUnsupportedError("ollama/mistral:7b")
    assert err.model_id == "ollama/mistral:7b"


def test_tool_unsupported_error_message_contains_model_id():
    err = ToolUnsupportedError("my-model")
    assert "my-model" in str(err)


def test_tool_unsupported_error_is_exception():
    assert issubclass(ToolUnsupportedError, Exception)


# ---------------------------------------------------------------------------
# Tool binding failure — tested through LangGraphEngine construction
# ---------------------------------------------------------------------------


def _make_engine(router):
    return LangGraphEngine(
        router=router,
        config=AgentConfig(),
        yolo=False,
        creds=ProviderCredentials(),
        depth=1,
        bus=EventBus(),
    )


def test_engine_construction_raises_tool_unsupported_when_bind_fails():
    """LangGraphEngine.__init__ raises ToolUnsupportedError when the model cannot bind tools."""
    router = MagicMock()
    router.current_model_id = "ollama/mistral:7b"
    model = MagicMock()
    model.bind_tools.side_effect = NotImplementedError("no tool support")
    router.get_current_model.return_value = model

    with pytest.raises(ToolUnsupportedError) as exc_info:
        _make_engine(router)

    assert exc_info.value.model_id == "ollama/mistral:7b"


def test_engine_construction_wraps_any_bind_exception():
    """Any exception from bind_tools is normalised to ToolUnsupportedError."""
    router = MagicMock()
    router.current_model_id = "some-model"
    model = MagicMock()
    original = ValueError("unexpected bind error")
    model.bind_tools.side_effect = original
    router.get_current_model.return_value = model

    with pytest.raises(ToolUnsupportedError) as exc_info:
        _make_engine(router)

    assert exc_info.value.__cause__ is original


def test_switch_model_raises_tool_unsupported_and_rolls_back():
    """switch_model raises ToolUnsupportedError and reverts to the previous model on failure."""
    from tests.mocks.mock_llm import MockModelRouter

    router = MockModelRouter()
    engine = _make_engine(router)

    # Swap the bound model's bind_tools to fail on the next switch
    engine._graph.bound_model = MagicMock()
    broken_model = MagicMock()
    broken_model.bind_tools.side_effect = RuntimeError("no tools")
    router._broken_model = broken_model

    original_get = router.get_current_model

    def patched_get(inference_config=None):
        if router.current_model_id == "broken-model":
            return broken_model
        return original_get(inference_config)

    router.get_current_model = patched_get

    with pytest.raises(ToolUnsupportedError):
        engine.switch_model("broken-model")

    # Router was rolled back to the original model id
    assert engine.current_model_id != "broken-model"

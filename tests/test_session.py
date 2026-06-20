# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for core/session.py — AgentSession."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from aia.config.defaults import ProviderCredentials
from aia.core.engine import TurnResult
from aia.core.session import AgentSession
from aia.core.exceptions import ToolUnsupportedError


def _creds(**kwargs):
    defaults = dict(
        google_key=None, openai_key=None, anthropic_key=None, openrouter_key=None, ollama_url=None
    )
    defaults.update(kwargs)
    return ProviderCredentials(**defaults)


def _make_session(model_id="test-model"):
    """Build an AgentSession with all heavy dependencies mocked out."""
    mock_router = MagicMock()
    mock_router.current_model_id = model_id

    mock_engine = MagicMock()
    mock_engine.current_model_id = model_id
    mock_engine.unknown_tool_slugs = []
    mock_engine.current_config = MagicMock()
    mock_engine.current_config.resolved_skills = []
    mock_engine.current_config.name = None

    with (
        patch("aia.core.session.ModelRouter", return_value=mock_router),
        patch("aia.core.session.LangGraphEngine", return_value=mock_engine),
    ):
        session = AgentSession(_creds(google_key="k"))

    return session, mock_router, mock_engine


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_construction_succeeds():
    session, _, _ = _make_session()
    assert session is not None


def test_construction_sets_thread_id():
    session, _, _ = _make_session()
    assert isinstance(session._thread_id, str)
    assert len(session._thread_id) == 36  # UUID4 canonical form


def test_construction_passes_model_id_to_router():
    mock_router = MagicMock()
    mock_router.current_model_id = "custom-model"

    with (
        patch("aia.core.session.ModelRouter", return_value=mock_router),
        patch("aia.core.session.LangGraphEngine", return_value=MagicMock()),
    ):
        AgentSession(_creds(google_key="k"), model_id="custom-model")

    mock_router.set_current_model.assert_called_once_with("custom-model")


def test_construction_raises_on_router_failure():
    with (patch("aia.core.session.ModelRouter", side_effect=ValueError("no keys")),):
        with pytest.raises(ValueError, match="no keys"):
            AgentSession(_creds())


def test_construction_raises_on_engine_failure():
    mock_router = MagicMock()
    mock_router.current_model_id = "x"

    with (
        patch("aia.core.session.ModelRouter", return_value=mock_router),
        patch("aia.core.session.LangGraphEngine", side_effect=RuntimeError("engine error")),
    ):
        with pytest.raises(RuntimeError, match="engine error"):
            AgentSession(_creds(google_key="k"))


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------


def test_current_model_id_reflects_engine():
    session, _, mock_engine = _make_session(model_id="gemini-flash")
    mock_engine.current_model_id = "gemini-flash"
    assert session.current_model_id == "gemini-flash"


def test_current_model_info_returns_none_for_unknown_id():
    session, mock_router, _ = _make_session()
    mock_router.current_model_id = "nonexistent-model-xyz"
    with patch("aia.core.session.get_model_by_id", return_value=None):
        assert session.current_model_info is None


def test_current_model_info_returns_model_info():
    session, _, _ = _make_session()
    mock_info = MagicMock()
    with patch("aia.core.session.get_model_by_id", return_value=mock_info):
        assert session.current_model_info is mock_info


# ---------------------------------------------------------------------------
# run / run_streaming
# ---------------------------------------------------------------------------


def test_run_delegates_to_engine_with_turn_request_and_thread_id():
    from aia.core.engine import TurnRequest

    session, _, mock_engine = _make_session()
    mock_engine.run.return_value = TurnResult(state={"final_output": "hello"})

    result = session.run(task="hi", directory_scope="/tmp/")

    mock_engine.run.assert_called_once_with(
        TurnRequest(task="hi", directory_scope="/tmp/", directory_allowed=False),
        session._thread_id,
    )
    assert result == {"final_output": "hello"}


def test_run_streaming_delegates_to_engine_with_turn_request_and_thread_id():
    from aia.core.engine import TurnRequest

    session, _, mock_engine = _make_session()
    mock_engine.run_streaming = AsyncMock(
        return_value=TurnResult(state={"final_output": "streamed"})
    )

    result = asyncio.run(session.run_streaming(task="stream this", directory_scope="./"))

    mock_engine.run_streaming.assert_called_once_with(
        TurnRequest(task="stream this", directory_scope="./", directory_allowed=False),
        session._thread_id,
    )
    assert result == {"final_output": "streamed"}


# ---------------------------------------------------------------------------
# new_thread
# ---------------------------------------------------------------------------


def test_new_thread_changes_thread_id():
    session, _, _ = _make_session()
    old_id = session._thread_id
    session.new_thread()
    assert session._thread_id != old_id


def test_new_thread_subsequent_run_uses_new_id():
    from aia.core.engine import TurnRequest

    session, _, mock_engine = _make_session()
    mock_engine.run.return_value = TurnResult(state={})

    session.new_thread()
    new_id = session._thread_id

    session.run("task")
    mock_engine.run.assert_called_once_with(
        TurnRequest(task="task", directory_scope="./", directory_allowed=False), new_id
    )


# ---------------------------------------------------------------------------
# switch_model
# ---------------------------------------------------------------------------


def test_switch_model_returns_true_on_success():
    session, _, mock_engine = _make_session()
    mock_engine.switch_model.return_value = True

    assert session.switch_model("new-model") is True
    mock_engine.switch_model.assert_called_once_with("new-model")


def test_switch_model_returns_false_on_failure():
    session, _, mock_engine = _make_session()
    mock_engine.switch_model.return_value = False

    assert session.switch_model("bad-model") is False


def test_switch_model_propagates_tool_unsupported_error():
    """ToolUnsupportedError raised by the engine must propagate to the caller."""
    session, _, mock_engine = _make_session()
    mock_engine.switch_model.side_effect = ToolUnsupportedError("no-tools-model")

    with pytest.raises(ToolUnsupportedError, match="no-tools-model"):
        session.switch_model("no-tools-model")

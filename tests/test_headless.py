# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Direct unit tests for the headless and batch runner functions."""

import asyncio
from io import StringIO
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest
from rich.console import Console

from aia.cli.headless import run_batch_mode, run_headless_mode
from aia.config.defaults import ProviderCredentials


def _console():
    buf = StringIO()
    return Console(file=buf, highlight=False, markup=False), buf


def _creds():
    return ProviderCredentials(
        google_key=None,
        openai_key=None,
        anthropic_key=None,
        openrouter_key=None,
        ollama_url=None,
    )


def _mock_session(response="result text"):
    session = MagicMock()
    session.run.return_value = {"final_output": response}
    session.run_streaming = AsyncMock(return_value={"final_output": response})
    session.bus = MagicMock()
    return session


@pytest.fixture(autouse=True)
def _allow_directory(monkeypatch):
    """Patch ensure_directory_allowed to return True for all headless tests."""
    monkeypatch.setattr(
        "aia.cli.headless.ensure_directory_allowed",
        lambda *_args, **_kwargs: True,
    )


# ---------------------------------------------------------------------------
# run_headless_mode
# ---------------------------------------------------------------------------


def test_run_headless_returns_zero_on_success():
    console, _ = _console()
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=_mock_session()):
        code = asyncio.run(run_headless_mode(console, "hello", _creds()))
    assert code == 0


def test_run_headless_prints_response():
    console, buf = _console()
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=_mock_session("the answer")):
        asyncio.run(run_headless_mode(console, "what is 2+2", _creds()))
    assert "the answer" in buf.getvalue()


def test_run_headless_llm_init_failure_returns_one():
    console, _ = _console()
    with patch("aia.cli.headless.AgentDispatcher.create", side_effect=RuntimeError("no key")):
        code = asyncio.run(run_headless_mode(console, "hello", _creds()))
    assert code == 1


def test_run_headless_llm_init_failure_prints_error():
    console, buf = _console()
    with patch("aia.cli.headless.AgentDispatcher.create", side_effect=RuntimeError("no key")):
        asyncio.run(run_headless_mode(console, "hello", _creds()))
    assert "Error" in buf.getvalue()


def test_run_headless_runtime_error_returns_one():
    console, _ = _console()
    session = _mock_session()
    session.run_streaming = AsyncMock(side_effect=RuntimeError("graph error"))
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=session):
        code = asyncio.run(run_headless_mode(console, "hello", _creds()))
    assert code == 1


def test_run_headless_passes_query_to_session():
    console, _ = _console()
    session = _mock_session()
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=session):
        asyncio.run(run_headless_mode(console, "specific query", _creds()))
    session.run_streaming.assert_called_once_with(
        task="specific query",
        directory_scope=ANY,
        directory_allowed=True,
    )


def test_run_headless_model_id_passed_to_session():
    console, _ = _console()
    with patch("aia.cli.headless.AgentDispatcher.create") as mock_create:
        mock_create.return_value = _mock_session()
        asyncio.run(run_headless_mode(console, "q", _creds(), model_id="gpt-4-turbo"))
    _, kwargs = mock_create.call_args
    assert kwargs.get("model_id") == "gpt-4-turbo"


# ---------------------------------------------------------------------------
# run_batch_mode
# ---------------------------------------------------------------------------


def test_run_batch_returns_zero_on_success(tmp_path):
    input_file = tmp_path / "prompts.txt"
    input_file.write_text("hello\nworld\n")
    console, _ = _console()
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=_mock_session()):
        code = asyncio.run(
            run_batch_mode(console, str(input_file), str(tmp_path / "out.txt"), _creds())
        )
    assert code == 0


def test_run_batch_writes_output_file(tmp_path):
    input_file = tmp_path / "prompts.txt"
    input_file.write_text("hello\n")
    output_file = tmp_path / "out.txt"
    console, _ = _console()
    with patch(
        "aia.cli.headless.AgentDispatcher.create", return_value=_mock_session("response text")
    ):
        asyncio.run(run_batch_mode(console, str(input_file), str(output_file), _creds()))
    assert output_file.exists()
    assert "response text" in output_file.read_text()


def test_run_batch_processes_all_queries(tmp_path):
    input_file = tmp_path / "prompts.txt"
    input_file.write_text("q1\nq2\nq3\n")
    console, _ = _console()
    session = _mock_session()
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=session):
        asyncio.run(run_batch_mode(console, str(input_file), str(tmp_path / "out.txt"), _creds()))
    assert session.run_streaming.call_count == 3


def test_run_batch_llm_init_failure_returns_one(tmp_path):
    input_file = tmp_path / "prompts.txt"
    input_file.write_text("q1\n")
    console, _ = _console()
    with patch("aia.cli.headless.AgentDispatcher.create", side_effect=RuntimeError("no key")):
        code = asyncio.run(
            run_batch_mode(console, str(input_file), str(tmp_path / "out.txt"), _creds())
        )
    assert code == 1


def test_run_batch_missing_input_file_returns_one(tmp_path):
    console, _ = _console()
    code = asyncio.run(
        run_batch_mode(
            console,
            str(tmp_path / "nonexistent.txt"),
            str(tmp_path / "out.txt"),
            _creds(),
        )
    )
    assert code == 1


def test_run_batch_skips_blank_lines(tmp_path):
    input_file = tmp_path / "prompts.txt"
    input_file.write_text("q1\n\n   \nq2\n")
    console, _ = _console()
    session = _mock_session()
    with patch("aia.cli.headless.AgentDispatcher.create", return_value=session):
        asyncio.run(run_batch_mode(console, str(input_file), str(tmp_path / "out.txt"), _creds()))
    assert session.run_streaming.call_count == 2

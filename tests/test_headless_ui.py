# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for headless_ui output."""

from io import StringIO

from rich.console import Console

from aia.ui.headless_ui import ConsoleUI

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _capturing_console() -> Console:
    """Return a Rich Console that writes to a StringIO buffer (no markup rendering)."""
    return Console(file=StringIO(), force_terminal=False, highlight=False)


def _output(console: Console) -> str:
    return console.file.getvalue()


def _ui_with_capture() -> tuple[ConsoleUI, Console]:
    """Return a ConsoleUI wired to a capturing console."""
    ui = ConsoleUI()
    ui.console = _capturing_console()
    return ui, ui.console


# ---------------------------------------------------------------------------
# ConsoleUI output
# ---------------------------------------------------------------------------


def test_headless_ui_show_error_writes_output():
    ui, console = _ui_with_capture()
    ui.show_error("disk full")
    assert "disk full" in _output(console)


def test_headless_ui_show_error_includes_details():
    ui, console = _ui_with_capture()
    ui.show_error("disk full", "only 10MB remain")
    out = _output(console)
    assert "disk full" in out
    assert "only 10MB remain" in out


def test_headless_ui_show_error_no_details():
    ui, console = _ui_with_capture()
    ui.show_error("clean error")
    assert "clean error" in _output(console)


def test_headless_ui_show_success_writes_output():
    ui, console = _ui_with_capture()
    ui.show_success("upload complete")
    assert "upload complete" in _output(console)


def test_headless_ui_show_warning_writes_output():
    ui, console = _ui_with_capture()
    ui.show_warning("rate limit approaching")
    assert "rate limit approaching" in _output(console)


def test_headless_ui_show_warning_custom_title():
    ui, console = _ui_with_capture()
    ui.show_warning("msg", title="Caution")
    out = _output(console)
    assert "Caution" in out
    assert "msg" in out


def test_headless_ui_show_info_writes_output():
    ui, console = _ui_with_capture()
    ui.show_info("session started")
    assert "session started" in _output(console)


def test_headless_ui_show_info_custom_title():
    ui, console = _ui_with_capture()
    ui.show_info("msg", title="Notice")
    out = _output(console)
    assert "Notice" in out
    assert "msg" in out


def test_headless_ui_show_progress_is_context_manager():
    ui, _ = _ui_with_capture()
    result = ui.show_progress("processing")
    assert hasattr(result, "__enter__") and hasattr(result, "__exit__")


def test_headless_ui_show_progress_yields_progress_object():
    ui, _ = _ui_with_capture()
    with ui.show_progress("working") as progress:
        assert progress is not None


def test_headless_ui_show_progress_progress_supports_add_task():
    ui, _ = _ui_with_capture()
    with ui.show_progress("loading") as progress:
        task_id = progress.add_task("", total=None)
        assert task_id is not None

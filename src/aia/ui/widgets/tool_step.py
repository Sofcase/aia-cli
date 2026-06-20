# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""ToolStep widget — shows a single tool call with running / done state."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import Collapsible, Static


class ToolStep(Widget):
    """One tool call rendered as ``⋯/✓/✗ <label>`` with expandable detail.

    Lifecycle::

        step = ToolStep(tool_name="bash", label="Run tests")
        await contents.mount(step)
        # … tool executes …
        step.finish(success=True, detail="exit 0")
    """

    GLYPH_RUNNING = "⋯"
    GLYPH_SUCCESS = "✓"
    GLYPH_FAILURE = "✗"

    DEFAULT_CSS = """
    ToolStep {
        height: auto;
        width: 1fr;
        padding: 0 1;
    }
    ToolStep .tool-detail {
        height: auto;
        color: $text-muted;
    }
    """

    def __init__(self, tool_name: str, label: str) -> None:
        super().__init__()
        self._tool_name = tool_name
        self._label = label

    def compose(self) -> ComposeResult:
        with Collapsible(title=f"{self.GLYPH_RUNNING} {self._label}", collapsed=True):
            yield Static("", classes="tool-detail")

    def finish(self, success: bool, detail: str = "") -> None:
        """Update the glyph and optionally populate the detail pane."""
        glyph = self.GLYPH_SUCCESS if success else self.GLYPH_FAILURE
        try:
            self.query_one(Collapsible).title = f"{glyph} {self._label}"
            if detail:
                self.query_one(".tool-detail", Static).update(detail)
        except Exception:
            pass

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""ThinkingBlock widget — collapsible reasoning display."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import Collapsible, Static


class ThinkingBlock(Widget):
    """Collapsible block that shows the tail of the agent's chain-of-thought.

    Mounted on first ``ThinkingReceived`` event; updated via
    :meth:`append_thinking` as further fragments arrive.
    """

    DEFAULT_CSS = """
    ThinkingBlock {
        height: auto;
        width: 1fr;
        margin-top: 1;
    }
    ThinkingBlock .thinking-text {
        height: auto;
        width: 1fr;
        color: $text-muted;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self._buffer: list[str] = []

    def compose(self) -> ComposeResult:
        with Collapsible(title="Thinking…", collapsed=True):
            yield Static("", classes="thinking-text")

    def append_thinking(self, fragment: str) -> None:
        """Append a reasoning fragment and refresh the preview."""
        self._buffer.append(fragment)
        tail = "".join(self._buffer)[-300:]
        try:
            self.query_one(".thinking-text", Static).update(tail)
        except Exception:
            pass

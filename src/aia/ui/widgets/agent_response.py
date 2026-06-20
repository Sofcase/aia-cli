# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""AgentResponse widget — streams agent output via MarkdownStream."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widget import Widget
from textual.widgets import Label, Markdown
from textual.widgets._markdown import MarkdownStream


class AgentResponse(Widget):
    """An agent turn rendered as ``─■ <streamed markdown>``.

    Lifecycle::

        response = AgentResponse()
        await contents.mount(response)
        response.init_stream()
        # For each token:
        await response.stream_token(fragment)
        # When the turn ends:
        await response.finish_stream()
    """

    DEFAULT_CSS = """
    AgentResponse {
        height: auto;
        width: 1fr;
        margin-top: 1;
    }
    AgentResponse Horizontal {
        height: auto;
    }
    AgentResponse .agent-glyph {
        width: 3;
        color: $aia-primary;
        content-align: left top;
    }
    AgentResponse .agent-content {
        width: 1fr;
        height: auto;
        padding: 0;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self._stream: MarkdownStream | None = None
        self.display = False

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Label("─■", classes="agent-glyph")
            yield Markdown("", classes="agent-content")

    def init_stream(self) -> None:
        """Create the MarkdownStream. Must be called after the widget is mounted."""
        md = self.query_one(Markdown)
        self._stream = Markdown.get_stream(md)

    async def stream_token(self, fragment: str) -> None:
        """Write a streaming token fragment to the Markdown widget."""
        if self._stream is None:
            return
        if not self.display:
            self.display = True
        await self._stream.write(fragment)
        try:
            self.app.query_one("#window").scroll_end(animate=False)
        except Exception:
            pass

    async def finish_stream(self) -> None:
        """Signal end-of-stream; flushes any buffered Markdown."""
        if self._stream is not None:
            await self._stream.stop()
            self._stream = None

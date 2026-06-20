# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""UserMessage widget — renders a user turn in the conversation."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widget import Widget
from textual.widgets import Label, Markdown


class UserMessage(Widget):
    """A user-submitted prompt rendered as ``❯ <markdown>``."""

    DEFAULT_CSS = """
    UserMessage {
        height: auto;
        width: 1fr;
        margin-top: 1;
    }
    UserMessage Horizontal {
        height: auto;
    }
    UserMessage .user-glyph {
        width: 2;
        color: $aia-primary;
        content-align: left top;
    }
    UserMessage .user-content {
        width: 1fr;
        height: auto;
        padding: 0;
    }
    """

    def __init__(self, content: str) -> None:
        super().__init__()
        self._content = content

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Label("❯", classes="user-glyph")
            yield Markdown(self._content, classes="user-content")

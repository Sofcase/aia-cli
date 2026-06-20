# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""StatusBar widget — session / usage info strip."""

from __future__ import annotations

import os

from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.widgets import Static

from aia.ui.colors import SECONDARY


class StatusBar(Static):
    """Single-line status strip showing cwd, token usage, model, and agent.

    Updated via :meth:`update_session` and :meth:`update_usage`.
    """

    DEFAULT_CSS = """
    StatusBar {
        height: 1;
        color: $text-muted;
        padding: 0 1;
    }
    """

    def __init__(self, **kwargs) -> None:
        super().__init__("", **kwargs)
        self._state: dict[str, str] = {}

    def update_session(self, agent_name: str | None, model_id: str | None) -> None:
        """Set agent name and/or model id, then re-render."""
        if agent_name is not None:
            self._state["agent"] = agent_name
        if model_id is not None:
            self._state["model"] = model_id
        self._refresh()

    def update_session_name(self, session_name: str | None) -> None:
        """Set the current session name, then re-render."""
        if session_name is not None:
            self._state["session"] = str(session_name)
        self._refresh()

    def update_usage(self, input_tokens: int, context_window: int) -> None:
        """Set token usage counts, then re-render."""
        self._state["tokens"] = f"{input_tokens}/{context_window}"
        self._refresh()

    def clear_usage(self) -> None:
        """Reset token display to the default '-- / --'."""
        self._state.pop("tokens", None)
        self._refresh()

    def update_yolo(self, active: bool) -> None:
        """Show or hide the YOLO mode indicator, then re-render."""
        self._state["yolo"] = "⚡ YOLO" if active else ""
        self._refresh()

    def _refresh(self) -> None:
        cwd = os.getcwd()
        right = Text()
        yolo_label = self._state.get("yolo", "")
        if yolo_label:
            right.append(yolo_label, style=Style(color=SECONDARY, bold=True))
            right.append("  ")
        plain_parts = [
            self._state.get("tokens", "-- / --"),
            self._state.get("session", ""),
            self._state.get("model", ""),
            self._state.get("agent", ""),
        ]
        right.append("  ".join(p for p in plain_parts if p))
        table = Table.grid(expand=True)
        table.add_column(ratio=1)
        table.add_column(justify="right")
        table.add_row(Text(cwd, no_wrap=True, overflow="ellipsis"), right)
        self.update(table)

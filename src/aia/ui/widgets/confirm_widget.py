# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""ConfirmWidget — inline tool-permission prompt."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import Static

if TYPE_CHECKING:
    from aia.ui.session_ctrl import SessionController


class ConfirmWidget(Widget):
    """Inline prompt asking the user to approve or deny a tool call.

    Mounted when a ``PermissionRequired`` message arrives.  Grabs focus on
    mount so ``y`` / ``n`` keys are captured immediately.  Removes itself from
    the DOM after the user responds.
    """

    can_focus = True

    BINDINGS = [
        Binding("y", "approve", "Yes"),
        Binding("n", "deny", "No"),
    ]

    DEFAULT_CSS = """
    ConfirmWidget {
        height: auto;
        padding: 0 1;
        border: solid $warning;
        margin: 1 0;
        color: $warning;
    }

    ConfirmWidget .preview {
        color: $text-muted;
        margin: 0 0 1 2;
    }
    """

    def __init__(
        self,
        future: asyncio.Future[bool],
        tool_name: str,
        path: str | None,
        args: dict,
        ctrl: "SessionController",
    ) -> None:
        super().__init__()
        self._future = future
        self._tool_name = tool_name
        self._path = path
        self._args = args
        self._ctrl = ctrl

    def compose(self) -> ComposeResult:
        summary = self._path or self._tool_name
        yield Static(f"⚠ The agent wants to {self._tool_name}: {summary}")
        preview = self._build_preview()
        if preview:
            yield Static(preview, classes="preview")
        yield Static("Press \\[y] to allow or \\[n] to deny")

    def _build_preview(self) -> str:
        """Return a short human-readable summary of the tool arguments."""
        _SKIP = {"path", "file_path", "filepath"}
        lines: list[str] = []
        for key, value in self._args.items():
            if key in _SKIP:
                continue
            text = str(value)
            if len(text) > 120:
                text = text[:117] + "..."
            # show only the first line of multi-line values
            first_line = text.splitlines()[0] if text.splitlines() else text
            lines.append(f"  {key}: {first_line}")
        return "\n".join(lines)

    def on_mount(self) -> None:
        pass

    def action_approve(self) -> None:
        self._ctrl.approve(self._future)
        self.remove()

    def action_deny(self) -> None:
        self._ctrl.deny(self._future)
        self.remove()

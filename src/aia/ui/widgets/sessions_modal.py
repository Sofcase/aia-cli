# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""SessionsModal — /sessions command overlay for the TUI."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Label, OptionList, Static
from textual.widgets.option_list import Option

from aia.ui.colors import PRIMARY


def _build_session_prompt(entry: dict, foreground_name: str) -> Text:
    """Build a Rich Text prompt for one session option row."""
    is_fg = entry["name"] == foreground_name
    t = Text()
    if is_fg:
        t.append("● ", style=f"bold {PRIMARY}")
    else:
        t.append("○ ")
    t.append(f"{entry['name']:<25}", style="bold" if is_fg else "")
    t.append(f"  {entry['model']}", style="dim")
    if entry["running"]:
        t.append("  [running]", style="dim yellow")
    return t


class SessionsModal(Screen[str | None]):
    """Full-screen session picker overlay.

    Dismisses with the selected session name (str) or None if cancelled.
    """

    BINDINGS = [
        Binding("escape", "dismiss_none", "Close", show=False),
    ]

    DEFAULT_CSS = """
    SessionsModal {
        background: transparent;
    }
    SessionsModal > Vertical {
        width: 1fr;
        height: 1fr;
        background: transparent;
    }
    SessionsModal #sessions-section-label {
        padding: 1 2 1 2;
        color: $aia-primary;
    }
    SessionsModal #sessions-body {
        height: 1fr;
        padding: 0 2;
    }
    SessionsModal OptionList {
        background: transparent;
        border: none;
        height: 1fr;
        scrollbar-size: 0 0;
        outline: none;
    }
    SessionsModal OptionList:focus {
        background: transparent;
        background-tint: transparent;
        border: none;
        outline: none;
    }
    SessionsModal OptionList > .option-list--option {
        padding: 0 1;
    }
    SessionsModal OptionList > .option-list--option-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    SessionsModal OptionList:focus > .option-list--option-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    SessionsModal OptionList > .option-list--option-hover {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    SessionsModal OptionList > .option-list--option-hover-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    SessionsModal OptionList:focus > .option-list--option-hover-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    SessionsModal #sessions-footer {
        padding: 0 2 1 2;
        color: $text-muted;
    }
    """

    def __init__(self, sessions: list[dict], foreground_name: str) -> None:
        super().__init__()
        self._sessions = sessions
        self._foreground_name = foreground_name

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("SESSIONS", id="sessions-section-label")
            if self._sessions:
                with VerticalScroll(id="sessions-body"):
                    yield self._build_option_list()
                yield Label(
                    "↑↓ scroll  •  enter  switch  •  esc  close",
                    id="sessions-footer",
                )
            else:
                yield Static("[dim]No active sessions.[/dim]", id="sessions-body")
                yield Label("esc  close", id="sessions-footer")

    def _build_option_list(self) -> OptionList:
        options = []
        for entry in self._sessions:
            prompt = _build_session_prompt(entry, self._foreground_name)
            options.append(Option(prompt, id=entry["name"]))
        return OptionList(*options, id="sessions-list")

    def on_mount(self) -> None:
        try:
            option_list = self.query_one("#sessions-list", OptionList)
            for i, opt in enumerate(option_list._options):
                if getattr(opt, "id", None) == self._foreground_name:
                    option_list.highlighted = i
                    break
            option_list.focus()
        except Exception:
            pass

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        name = event.option_id
        if name:
            self.dismiss(name)

    def action_dismiss_none(self) -> None:
        self.dismiss(None)

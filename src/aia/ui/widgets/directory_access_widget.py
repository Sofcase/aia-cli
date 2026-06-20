# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""DirectoryAccessWidget — inline directory permission prompt."""

from __future__ import annotations

import asyncio

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from aia.ui.colors import PRIMARY


class DirectoryAccessWidget(Widget):
    """Inline widget that asks the user to grant directory access on startup.

    Mounts inside ``#contents`` before the session starts.  Resolves
    *future* with one of ``"yes"`` (session), ``"remember"`` (persist), or
    ``"no"`` (deny) and removes itself from the DOM.
    """

    can_focus = True

    BINDINGS = [
        Binding("escape", "deny", show=False),
    ]

    DEFAULT_CSS = """
    DirectoryAccessWidget {
        height: auto;
        padding: 1 2;
        border: solid $aia-primary;
        margin: 1 0;
    }
    DirectoryAccessWidget .dir-title {
        color: $aia-primary;
        text-style: bold;
        margin-bottom: 1;
    }
    DirectoryAccessWidget .dir-path {
        color: $aia-primary;
        text-style: bold;
        margin-bottom: 1;
    }
    DirectoryAccessWidget .dir-warn {
        color: $warning;
        margin-bottom: 1;
    }
    DirectoryAccessWidget .dir-body {
        margin-bottom: 1;
    }
    DirectoryAccessWidget OptionList {
        height: auto;
        background: transparent;
        border: none;
        outline: none;
        padding: 0;
    }
    DirectoryAccessWidget OptionList:focus {
        background: transparent;
        border: none;
        outline: none;
    }
    DirectoryAccessWidget OptionList > .option-list--option {
        padding: 0 1;
    }
    DirectoryAccessWidget OptionList > .option-list--option-highlighted {
        background: $panel;
        color: $text;
        text-style: none;
    }
    DirectoryAccessWidget OptionList:focus > .option-list--option-highlighted {
        background: $panel;
        color: $text;
        text-style: none;
    }
    DirectoryAccessWidget OptionList > .option-list--option-hover {
        background: $panel;
        color: $text;
        text-style: none;
    }
    DirectoryAccessWidget OptionList > .option-list--option-hover-highlighted {
        background: $panel;
        color: $text;
        text-style: none;
    }
    DirectoryAccessWidget .dir-footer {
        color: $text-muted;
        margin-top: 1;
    }
    """

    def __init__(self, folder: str, future: asyncio.Future[str]) -> None:
        super().__init__()
        self._folder = folder
        self._future = future

    _CHOICES: list[tuple[str, str]] = [
        ("yes", "Allow for this session"),
        ("remember", "Allow for all sessions"),
        ("no", "Don't allow"),
    ]

    def _make_prompt(self, label: str, highlighted: bool = False) -> Text:
        t = Text()
        if highlighted:
            t.append("✓ ", style=f"bold {PRIMARY}")
        else:
            t.append("  ")
        t.append(label)
        return t

    def _make_option(self, option_id: str, label: str, highlighted: bool = False) -> Option:
        return Option(self._make_prompt(label, highlighted), id=option_id)

    def compose(self) -> ComposeResult:
        yield Static("Allow Directory Access", classes="dir-title")
        yield Static(
            "aia CLI is requesting access to read, write, and delete files in:",
            classes="dir-body",
        )
        yield Static(self._folder, classes="dir-path")
        yield Static("⚠  Only allow directories you own and trust.", classes="dir-warn")
        yield OptionList(
            *[
                self._make_option(oid, label, i == 0)
                for i, (oid, label) in enumerate(self._CHOICES)
            ],
            id="dir-options",
        )
        yield Static("↑↓ move  •  enter select", classes="dir-footer")

    def on_mount(self) -> None:
        self.query_one(OptionList).focus()

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        option_list = self.query_one(OptionList)
        for i, (_, label) in enumerate(self._CHOICES):
            option_list.replace_option_prompt_at_index(
                i, self._make_prompt(label, highlighted=(i == event.option_index))
            )

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self._resolve(str(event.option.id))

    def action_deny(self) -> None:
        self._resolve("no")

    def _resolve(self, decision: str) -> None:
        if not self._future.done():
            self._future.set_result(decision)
        self.remove()

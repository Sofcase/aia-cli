# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""SkillsModal — /skills command overlay for the TUI."""

from __future__ import annotations

from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Label, Static

from aia.ui.colors import PRIMARY


class SkillsModal(Screen):
    """Lists skills available for the current agent. ESC dismisses."""

    BINDINGS = [
        Binding("escape", "dismiss", "Close", show=False),
    ]

    DEFAULT_CSS = """
    SkillsModal {
        background: transparent;
    }
    SkillsModal > Vertical {
        width: 1fr;
        height: 1fr;
        background: transparent;
    }
    SkillsModal #skills-title {
        padding: 1 2 0 2;
        color: $aia-primary;
    }
    SkillsModal #skills-body {
        height: 1fr;
        padding: 1 2;
        scrollbar-size: 0 0;
    }
    SkillsModal #skills-footer {
        padding: 0 2 1 2;
        color: $text-muted;
    }
    """

    def __init__(self, skills: list) -> None:
        super().__init__()
        self._skills = skills

    def _build_content(self) -> object:
        parts: list = []

        if not self._skills:
            parts.append(Text("No skills available for this agent.", style="dim"))
            return parts[0]

        table = Table(show_header=True, box=None, padding=(0, 2), expand=False)
        table.add_column("Tag", style=f"bold {PRIMARY}", no_wrap=True)
        table.add_column("Name")
        table.add_column("Description")
        for skill in self._skills:
            tag = f"#{skill.slug}" if skill.slug else ""
            table.add_row(tag, skill.name or "", skill.description or "")

        from rich.console import Group

        parts.append(table)
        parts.append(Text(""))
        parts.append(
            Text.from_markup(
                f"[dim]Tag a skill inline: [bold {PRIMARY}]review this code #pep8[/bold {PRIMARY}][/dim]"
            )
        )
        return Group(*parts)

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("SKILLS", id="skills-title")
            with VerticalScroll(id="skills-body"):
                yield Static(self._build_content(), id="skills-content")
            yield Label("↑↓ scroll  •  esc  close", id="skills-footer")

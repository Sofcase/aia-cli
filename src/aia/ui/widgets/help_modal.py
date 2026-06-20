# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""HelpModal — /help command overlay for the TUI."""

from __future__ import annotations

from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Label, Static

from aia.ui.widgets.configure_services import build_configure_services_renderable


def _build_help_content() -> Group:
    """Build the Rich renderable for the help modal body."""
    parts: list = []

    # ── Commands ──────────────────────────────────────────────────────────────────────────
    parts.append(Text("COMMANDS", style="bold white"))
    parts.append(Text(""))

    cmd_table = Table(show_header=False, box=None, padding=(0, 2), expand=False)
    cmd_table.add_column(style="white", no_wrap=True, min_width=30)
    cmd_table.add_column(style="white")
    cmd_table.add_row("/models", "List and switch AI model")
    cmd_table.add_row("/agents", "List and switch agent")
    cmd_table.add_row("/skills", "List available skills")
    cmd_table.add_row("/sessions", "List and switch sessions")
    cmd_table.add_row("/session new [@agent]", "Start a new session")
    cmd_table.add_row("/session rename <name>", "Rename the current session")
    cmd_table.add_row("/session close <name>", "Close a session")
    cmd_table.add_row("/compact", "Summarize and compress conversation history")
    cmd_table.add_row("/clear", "Clear the screen")
    cmd_table.add_row("/help", "Show this help")
    cmd_table.add_row("/exit", "Exit aia CLI")
    parts.append(cmd_table)

    parts.append(Text(""))

    # ── Shortcuts ────────────────────────────────────────────────────────────────────────
    parts.append(Text("SHORTCUTS", style="bold white"))
    parts.append(Text(""))

    shortcut_table = Table(show_header=False, box=None, padding=(0, 2), expand=False)
    shortcut_table.add_column(style="white", no_wrap=True, min_width=30)
    shortcut_table.add_column(style="white")
    shortcut_table.add_row("#skill-name [message]", "Use a skill for the current task")
    shortcut_table.add_row("@agent-name <task>", "Run a task with a background agent")
    parts.append(shortcut_table)

    parts.append(Text(""))

    # ── Configure AI Services ───────────────────────────────────────────────────
    parts.append(build_configure_services_renderable())

    return Group(*parts)


class HelpModal(Screen):
    """Informational help overlay. ESC dismisses."""

    BINDINGS = [
        Binding("escape", "dismiss", "Close", show=False),
    ]

    DEFAULT_CSS = """
    HelpModal {
        background: transparent;
    }
    HelpModal > Vertical {
        width: 1fr;
        height: 1fr;
        background: transparent;
    }
    HelpModal #help-title {
        padding: 1 2 0 2;
        color: $aia-primary;
    }
    HelpModal #help-body {
        height: 1fr;
        padding: 1 2;
        scrollbar-size: 0 0;
    }
    HelpModal #help-footer {
        padding: 0 2 1 2;
        color: $text-muted;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("HELP", id="help-title")
            with VerticalScroll(id="help-body"):
                yield Static(_build_help_content(), id="help-content")
            yield Label("↑↓ scroll  •  esc  close", id="help-footer")

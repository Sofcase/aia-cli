# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""AgentsModal — /agents command overlay for the TUI."""

from __future__ import annotations

from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Label, OptionList, Static
from textual.widgets.option_list import Option

from aia.ui.colors import PRIMARY

_SCOPE_LABELS = {
    "builtin": "Built-in",
    "project": "Project  (.aia/agents/)",
    "user": "User  (~/.aia/agents/)",
}


def _agent_scope(source_file: str | None) -> str:
    if not source_file:
        return "builtin"
    p = str(source_file)
    if str(Path.home()) in p:
        return "user"
    if ".aia/agents" in p:
        return "project"
    return "builtin"


def _build_agent_prompt(agent: dict, active_name: str) -> Text:
    is_active = agent["name"] == active_name
    t = Text()
    if is_active:
        t.append("✓ ", style=f"bold {PRIMARY}")
    else:
        t.append("  ")
    t.append(f"{agent['name']:<25}", style="bold" if is_active else "")
    if agent.get("description"):
        t.append(f"  {agent['description']}", style="dim")
    return t


class AgentsModal(Screen[str | None]):
    """Full-screen agent picker overlay.

    Dismisses with the selected agent slug (str) or None if cancelled.
    """

    BINDINGS = [
        Binding("escape", "dismiss_none", "Close", show=False),
    ]

    DEFAULT_CSS = """
    AgentsModal {
        background: transparent;
    }
    AgentsModal > Vertical {
        width: 1fr;
        height: 1fr;
        background: transparent;
    }
    AgentsModal #agents-section-label {
        padding: 1 2 1 2;
        color: $aia-primary;
    }
    AgentsModal #agents-body {
        height: 1fr;
        padding: 0 2;
    }
    AgentsModal #agents-empty {
        height: 1fr;
        padding: 1 2;
    }
    AgentsModal OptionList {
        background: transparent;
        border: none;
        height: 1fr;
        scrollbar-size: 0 0;
        outline: none;
    }
    AgentsModal OptionList:focus {
        background: transparent;
        background-tint: transparent;
        border: none;
        outline: none;
    }
    AgentsModal OptionList > .option-list--option {
        padding: 0 1;
    }
    AgentsModal OptionList > .option-list--option-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    AgentsModal OptionList:focus > .option-list--option-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    AgentsModal OptionList > .option-list--option-hover {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    AgentsModal OptionList > .option-list--option-hover-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    AgentsModal OptionList:focus > .option-list--option-hover-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    AgentsModal #agents-footer {
        padding: 0 2 1 2;
        color: $text-muted;
    }
    """

    def __init__(self, agents: list[dict], active_name: str) -> None:
        """
        agents: list of dicts with keys: slug, name, description, source_file
        active_name: the current agent name
        """
        super().__init__()
        self._agents = agents
        self._active_name = active_name
        self._has_agents = bool(agents)

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("AGENTS", id="agents-section-label")
            if self._has_agents:
                with VerticalScroll(id="agents-body"):
                    yield self._build_option_list()
                yield Label(
                    "↑↓ scroll  •  enter  select  •  esc  close",
                    id="agents-footer",
                )
            else:
                yield Static(
                    "[dim]No agents found.\n\nPlace [bold]*.agent.md[/bold] files in "
                    "[bold].aia/agents/[/bold] or [bold]~/.aia/agents/[/bold][/dim]",
                    id="agents-empty",
                )
                yield Label("esc  close", id="agents-footer")

    def _build_option_list(self) -> OptionList:
        options: list = []

        # Group agents by scope preserving order
        groups: dict[str, list[dict]] = {"builtin": [], "project": [], "user": []}
        for agent in self._agents:
            scope = _agent_scope(agent.get("source_file"))
            groups[scope].append(agent)

        first_group = True
        for scope_key, scope_agents in groups.items():
            if not scope_agents:
                continue
            if not first_group:
                options.append(Option(Text(""), id=f"__sep__{scope_key}", disabled=True))
            first_group = False

            header = Text(_SCOPE_LABELS[scope_key], style="bold dim")
            options.append(Option(header, id=f"__scope__{scope_key}", disabled=True))

            for agent in scope_agents:
                prompt = _build_agent_prompt(agent, self._active_name)
                options.append(Option(prompt, id=agent["slug"]))

        return OptionList(*options, id="agents-list")

    def on_mount(self) -> None:
        if not self._has_agents:
            return
        try:
            option_list = self.query_one("#agents-list", OptionList)
            active_agent = next((a for a in self._agents if a["name"] == self._active_name), None)
            if active_agent:
                for i, opt in enumerate(option_list._options):
                    if getattr(opt, "id", None) == active_agent["slug"]:
                        option_list.highlighted = i
                        break
            option_list.focus()
        except Exception:
            pass

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        option_id = event.option_id
        if (
            option_id
            and not option_id.startswith("__scope__")
            and not option_id.startswith("__sep__")
        ):
            self.dismiss(option_id)

    def action_dismiss_none(self) -> None:
        self.dismiss(None)

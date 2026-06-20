# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""ConfigureServicesWidget — reusable AI provider setup panel."""

from __future__ import annotations

from rich.console import Group
from rich.table import Table
from rich.text import Text

from textual.widgets import Static

from aia.ui.colors import SECONDARY

_SVC_ROWS = [
    ("Google Gemini", "export GOOGLE_API_KEY='your-key'"),
    ("OpenAI GPT", "export OPENAI_API_KEY='your-key'"),
    ("Anthropic Claude", "export ANTHROPIC_API_KEY='your-key'"),
    ("Openrouter", "export OPENROUTER_API_KEY='your-key'"),
    ("Ollama (local)", "export OLLAMA_BASE_URL='http://localhost:11434'"),
    ("Model config file", "~/.aia/config.yaml"),
]


def build_configure_services_renderable(*, show_intro: bool = False) -> Group:
    """Return a Rich Group renderable for the configure-AI-services panel.

    Args:
        show_intro: When True, prepend a "No AI services configured." warning
                    line (used by ModelsModal when no provider is set up).
    """
    parts: list = []

    if show_intro:
        parts.append(Text("No AI services configured.", style=f"bold {SECONDARY}"))
        parts.append(Text(""))
        parts.append(Text("Set one of the following to get started:", style="dim"))
        parts.append(Text(""))

    parts.append(Text("CONFIGURE AI SERVICES", style="bold white"))
    parts.append(Text(""))

    svc_table = Table(show_header=False, box=None, padding=(0, 2), expand=False)
    svc_table.add_column(style="white", no_wrap=True, min_width=30)
    svc_table.add_column(style="white")
    for label, value in _SVC_ROWS:
        svc_table.add_row(label, value)
    parts.append(svc_table)

    return Group(*parts)


class ConfigureServicesWidget(Static):
    """Static widget rendering the AI provider setup instructions.

    Pass ``show_intro=True`` to include the "No AI services configured."
    warning (used in ModelsModal). Omit it for the plain help panel view.
    """

    def __init__(self, *, show_intro: bool = False, **kwargs) -> None:
        super().__init__(build_configure_services_renderable(show_intro=show_intro), **kwargs)

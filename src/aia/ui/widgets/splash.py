# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""SplashWidget — startup branding shown on SessionReady."""

from __future__ import annotations

from rich.console import Group as RichGroup
from rich.text import Text

from textual.widgets import Static

from aia.ui.branding import make_logo_renderable
from aia.ui.colors import PRIMARY
from aia.ui.style import STYLE_BODY, STYLE_DIM

# ---------------------------------------------------------------------------
# Tips content — lives here because it only appears in the TUI splash
# ---------------------------------------------------------------------------

WORKFLOW_TIPS = [
    "Ask questions or edit files in your workspace.",
    "Be specific with your prompts for the best results.",
    ("Use ", "/help", " to view all available commands and capabilities."),
]


def _tips_renderable():
    items: list = [Text("Tips for getting started:", style=STYLE_BODY)]
    for idx, tip in enumerate(WORKFLOW_TIPS, 1):
        line = Text()
        line.append(f"{idx}. ", style=STYLE_DIM)
        if isinstance(tip, tuple):
            pre, command, post = tip
            line.append(pre, style=STYLE_BODY)
            line.append(command, style=f"bold {PRIMARY}")
            line.append(post, style=STYLE_BODY)
        else:
            line.append(tip, style=STYLE_BODY)
        items.append(line)
    items.append(Text(""))
    return RichGroup(*items)


class SplashWidget(Static):
    """Renders the aia CLI logo, version, and workflow tips on session start."""

    DEFAULT_CSS = """
    SplashWidget {
        height: auto;
        padding: 0 1 1 1;
    }
    """

    def __init__(self) -> None:
        super().__init__(RichGroup(make_logo_renderable(), _tips_renderable()))

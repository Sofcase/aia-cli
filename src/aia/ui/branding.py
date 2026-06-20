# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from rich.console import Console
from rich.text import Text

from aia import __version__
from aia.ui.colors import SECONDARY, PRIMARY
from aia.ui.style import STYLE_BODY

# ============================================================================
# BLOCK LOGO - Stylized 'a' wordmark
# ============================================================================

LOGO_YELLOW = SECONDARY
LOGO_GREEN = PRIMARY

# Each tuple: (accent part, body part)
LOGO_LINES = [
    ("", "     ███████"),
    ("", "     ██   ██"),
    ("", "          ██"),
    ("   ██", "  █████"),
    ("", "          ██"),
    ("", "     ██   ██"),
]


def make_logo_renderable():
    """Logo + version — suitable for any surface (console, TUI, login)."""
    from rich.console import Group as RichGroup

    items: list = [Text("")]
    for yellow_part, green_part in LOGO_LINES:
        line = Text()
        line.append(yellow_part, style=f"bold {LOGO_YELLOW}")
        line.append(green_part, style=f"bold {LOGO_GREEN}")
        items.append(line)
    version_line = Text()
    version_line.append("aia CLI    ", style=STYLE_BODY)
    version_line.append(f"v{__version__}", style=STYLE_BODY)
    items += [Text(""), version_line, Text("")]
    return RichGroup(*items)


def render_logo() -> None:
    """Print logo + version to the console."""
    Console().print(make_logo_renderable())

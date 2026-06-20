# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from rich.style import Style

from aia.ui.colors import BORDER_DIM, TEXT_PRIMARY

# ============================================================================
# STYLE DEFINITIONS
# ============================================================================

STYLE_BODY = Style(color=TEXT_PRIMARY)
STYLE_DIM = Style(color=TEXT_PRIMARY, dim=True)

# ============================================================================
# ACTION MARKERS
# ============================================================================

MARKER_MODIFY = "●"
MARKER_CREATE = "●"


# ============================================================================
# SEPARATOR
# ============================================================================


def separator_line(width: int) -> str:
    """Return a full-width horizontal rule markup string.

    Args:
        width: Number of columns to fill.

    Returns:
        Rich markup string of ``─`` characters styled with ``BORDER_DIM``.
    """
    return f"[{BORDER_DIM}]{'─' * width}[/{BORDER_DIM}]"

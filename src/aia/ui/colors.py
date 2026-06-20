# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import os

# ============================================================================
# CORE VISUAL PALETTE
# ============================================================================


PRIMARY = "#1dff75"
SECONDARY = "#ffbb00"
FOREGROUND = "#1dff75"
BACKGROUND = "#1dff75"
TEXT_PRIMARY = "#FFFFFF"
LOGO_PRIMARY = "#1dff75"
WHITE = TEXT_PRIMARY
BORDER_DIM = "#333333"

# Semantic colours used across the UI
MODAL_SURFACE = "#1a1a1a"
MODAL_BOOST = "#252525"
TEXT = "#e0e0e0"
TEXT_MUTED = "#666666"
ERROR = "#ff5555"
WARNING = SECONDARY  # amber
SUCCESS = PRIMARY  # green

# ---------------------------------------------------------------------------
# Textual CSS variable map — passed to App.get_theme_variable_defaults() to
# bridge Python → TCSS.  Every entry is available as $name in any widget
# DEFAULT_CSS or App CSS block.
#
# NOTE: AiaApp uses THEME = "ansi-dark" which sets $background, $surface,
# and $panel to ansi_default — keeping the main chat surface transparent to
# the terminal background.  Modal widgets must NOT use $surface/$boost;
# instead they reference $aia-modal-bg and $aia-modal-boost defined here.
# ---------------------------------------------------------------------------
THEME: dict[str, str] = {
    # aia-specific branding
    "aia-primary": PRIMARY,
    "aia-secondary": SECONDARY,
    "border-dim": BORDER_DIM,
    # Modal card backgrounds (ansi-dark doesn't set these, so we own them)
    "aia-modal-bg": MODAL_SURFACE,
    "aia-modal-boost": MODAL_BOOST,
    # Semantic text/status colours
    "text-muted": TEXT_MUTED,
    "error": ERROR,
    "warning": WARNING,
    "success": SUCCESS,
}

# ============================================================================
# COLOR DETECTION & SMART FALLBACK
# ============================================================================


def get_color_support():
    """Detect terminal color support level."""
    colorterm = os.environ.get("COLORTERM", "")
    term = os.environ.get("TERM", "")

    # Check for 24-bit TrueColor support
    if "truecolor" in colorterm or "24bit" in colorterm:
        return "truecolor"

    # Check for 256-color support
    if "256" in term:
        return "256"

    # Default to 16-color
    return "16"


# Determine best colors for current terminal
_COLOR_SUPPORT = get_color_support()

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""SystemNote widget — severity-typed informational message."""

from __future__ import annotations

from rich.markup import escape
from textual.widgets import Static


class SystemNote(Static):
    """A one-line system message with severity glyph and colour.

    Severity values: ``"info"``, ``"warning"``, ``"error"``, ``"success"``.
    """

    SEVERITY_GLYPHS: dict[str, str] = {
        "info": "ℹ",
        "warning": "⚠",
        "error": "✖",
        "success": "✓",
    }

    DEFAULT_CSS = """
    SystemNote {
        height: auto;
        padding: 0 1;
    }
    SystemNote.system-note--info    { color: $text-muted; }
    SystemNote.system-note--warning { color: $warning; }
    SystemNote.system-note--error   { color: $error; }
    SystemNote.system-note--success { color: $success; }
    """

    def __init__(self, message: str, severity: str = "info") -> None:
        glyph = self.SEVERITY_GLYPHS.get(severity, "ℹ")
        super().__init__(
            f"{glyph} {escape(message)}",
            classes=f"system-note system-note--{severity}",
        )

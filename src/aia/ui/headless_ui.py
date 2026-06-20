# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import sys
from contextlib import contextmanager
from typing import Literal

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.text import Text

from aia.ui.colors import PRIMARY, SECONDARY
from aia.ui.style import MARKER_CREATE, MARKER_MODIFY

# ---------------------------------------------------------------------------
# TTY helpers
# ---------------------------------------------------------------------------


def _has_tty() -> bool:
    """Return True if ``/dev/tty`` can be opened for interactive input."""
    try:
        tty = open("/dev/tty", "r")
        tty.close()
        return True
    except OSError:
        return False


def _read_line(prompt: str) -> str | None:
    """
    Read a line from the terminal.

    Uses ``/dev/tty`` when stdin is piped so interactive prompts work in
    non-interactive pipelines (e.g. ``aia -p "..."``).
    """
    try:
        if sys.stdin.isatty():
            return input(prompt)
        sys.stderr.write(prompt)
        sys.stderr.flush()
        with open("/dev/tty", "r") as tty:
            return tty.readline().rstrip("\n")
    except (EOFError, OSError):
        return None


def _ask_yn(prompt: str) -> bool:
    """Prompt ``<prompt> [y/N]`` and return True only for 'y' / 'yes'."""
    answer = _read_line(f"{prompt} [y/N] ")
    if answer is None:
        return False
    return answer.strip().lower() in ("y", "yes")


def _ask_choice(prompt: str, choices: list[str]) -> str | None:
    """
    Print a numbered list of *choices*, read a number, and return the selected
    value.  Returns None when the input is missing, invalid, or out of range.
    """
    for i, choice in enumerate(choices, 1):
        sys.stdout.write(f"  {i}. {choice}\n")
    sys.stdout.flush()
    raw = _read_line(f"{prompt} [1-{len(choices)}]: ")
    if raw is None:
        return None
    try:
        idx = int(raw.strip()) - 1
        if 0 <= idx < len(choices):
            return choices[idx]
    except ValueError:
        pass
    return None


# ---------------------------------------------------------------------------
# ConsoleUI — status messages and progress
# ---------------------------------------------------------------------------


class ConsoleUI:
    """Rich console renderer for headless and pre-TUI output."""

    def __init__(self):
        self.console = Console()

    @contextmanager
    def show_progress(self, task_description: str):
        """Animated spinner context manager for blocking operations."""
        progress = Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            console=self.console,
            transient=True,
        )
        with progress:
            yield progress

    def show_error(self, message: str, details: str | None = None) -> None:
        """Display an error message."""
        self.console.print(f"Error: {message}", style="red")
        if details:
            self.console.print(details, style="dim red")

    def show_success(self, message: str) -> None:
        """Display a success message."""
        self.console.print(f"OK: {message}", style="green")

    def show_warning(self, message: str, title: str = "Warning") -> None:
        """Display a warning message."""
        self.console.print(f"{title}: {message}", style="yellow")

    def show_info(self, message: str, title: str = "Info") -> None:
        """Display an info message."""
        self.console.print(f"{title}: {message}")


# ---------------------------------------------------------------------------
# Directory access prompt
# ---------------------------------------------------------------------------


def prompt_allow_directory(folder_path: str) -> Literal["yes", "remember", "no"] | None:
    """
    Prompt the user to allow aia to operate within a directory.

    Returns:
        "yes"      - Allow this session only
        "remember" - Allow and persist across sessions
        "no"       - Do not allow (task will be cancelled)
        None       - No TTY available; caller should display an error
    """
    if not sys.stdin.isatty() and not _has_tty():
        return None

    console = Console()

    warning_text = Text()
    warning_text.append("aia", style=f"bold {PRIMARY}")
    warning_text.append(
        " is requesting access to read, write, and delete files in\n", style="white"
    )
    warning_text.append(f"{folder_path}", style=f"bold {PRIMARY}")
    warning_text.append("\n\n", style="white")
    warning_text.append("⚠  ", style=f"bold {SECONDARY}")
    warning_text.append("Only allow directories you own and trust.\n\n", style="white italic")
    warning_text.append("aia", style=f"bold {PRIMARY}")
    warning_text.append(" will be able to read, write, and delete files", style="white")
    warning_text.append(
        " only within this path (and sub-directories). Your data is your"
        " responsibility — ensure this directory is backed up or non-critical",
        style="white",
    )
    warning_text.append(".\n\n", style="white")
    warning_text.append("aia", style=f"bold {PRIMARY}")
    warning_text.append(
        " is an AI agent. Verify all actions and outputs before relying on them.", style="white"
    )

    console.print(
        Panel(
            warning_text,
            title="[bold]Allow Directory Access[/bold]",
            border_style=PRIMARY,
            padding=(1, 2),
        )
    )

    answer = _ask_choice(
        "Allow aia to operate in this directory?",
        ["Yes, this session only", "Yes, always allow this directory", "No"],
    )

    if answer is None or answer == "No":
        return "no"
    elif answer.startswith("Yes, always"):
        return "remember"
    else:
        return "yes"


# ---------------------------------------------------------------------------
# Tool confirmation prompts
# ---------------------------------------------------------------------------


def prompt_write_action(resolved_path: str, args: dict) -> bool:
    """
    Prompt user to confirm writing (creating or overwriting) a file.

    Always shows the resolved absolute path.
    """
    from pathlib import Path as _Path

    console = Console()
    will_overwrite = _Path(resolved_path).exists()
    verb = "overwrite" if will_overwrite else "create"
    marker = MARKER_MODIFY if will_overwrite else MARKER_CREATE

    panel_text = Text()
    panel_text.append(f"{marker} ", style=f"bold {PRIMARY}")
    panel_text.append(f"This will {verb}: ", style=f"{PRIMARY} bold")
    panel_text.append(f"{resolved_path}\n", style="white")
    if will_overwrite:
        panel_text.append("\nExisting file contents will be replaced.", style="dim")

    console.print(
        Panel(
            panel_text,
            title=f"[bold {PRIMARY}]Write File[/bold {PRIMARY}]",
            border_style=PRIMARY,
            padding=(0, 2),
        )
    )

    return _ask_yn(f"{verb.capitalize()} this file?")


def prompt_edit_action(resolved_path: str, args: dict) -> bool:
    """
    Prompt user to confirm an in-place file edit, showing old and new strings.

    Always shows the resolved absolute path.
    """
    old_string = args.get("old_string", "")
    new_string = args.get("new_string", "")
    console = Console()

    panel_text = Text()
    panel_text.append(f"{MARKER_MODIFY} ", style=f"bold {PRIMARY}")
    panel_text.append("File: ", style="white bold")
    panel_text.append(f"{resolved_path}\n\n", style="white")
    panel_text.append("Replace:\n", style="bold red")
    for line in old_string.splitlines() or [""]:
        panel_text.append(f"  - {line}\n", style="red")
    panel_text.append("\nWith:\n", style="bold green")
    for line in new_string.splitlines() or [""]:
        panel_text.append(f"  + {line}\n", style="green")

    console.print(
        Panel(
            panel_text,
            title=f"[bold {PRIMARY}]Edit File[/bold {PRIMARY}]",
            border_style=PRIMARY,
            padding=(1, 2),
        )
    )

    return _ask_yn("Apply this edit?")


def prompt_copy_action(resolved_path: str, args: dict) -> bool:
    """
    Prompt user to confirm copying a file or directory.

    Always shows the resolved absolute source path and destination.
    """
    console = Console()
    dest = args.get("destination", "(unknown)")

    panel_text = Text()
    panel_text.append(f"{MARKER_CREATE} ", style=f"bold {PRIMARY}")
    panel_text.append("From: ", style="white bold")
    panel_text.append(f"{resolved_path}\n", style="white")
    panel_text.append("  To: ", style="white bold")
    panel_text.append(f"{dest}\n", style="white")

    console.print(
        Panel(
            panel_text,
            title=f"[bold {PRIMARY}]Copy[/bold {PRIMARY}]",
            border_style=PRIMARY,
            padding=(1, 2),
        )
    )

    return _ask_yn("Copy this item?")


def prompt_trash_action(resolved_path: str, args: dict) -> bool:
    """
    Prompt user to confirm moving a file/directory to the system trash.

    Always shows the RESOLVED ABSOLUTE path — never a relative or LLM-supplied path.
    """
    console = Console()

    warning_text = Text()
    warning_text.append("⚠  ", style="bold red")
    warning_text.append("The following will be moved to the ", style="white")
    warning_text.append("system trash", style="bold red")
    warning_text.append(":\n\n", style="white")
    warning_text.append(f"  {resolved_path}\n", style="bold white")
    warning_text.append(
        "\nThis is a destructive operation. Recovery is possible via"
        " your system trash, but not guaranteed.",
        style="dim",
    )

    console.print(
        Panel(
            warning_text,
            title="[bold red]Move to Trash[/bold red]",
            border_style="red",
            padding=(1, 2),
        )
    )

    return _ask_yn("Move this item to trash?")

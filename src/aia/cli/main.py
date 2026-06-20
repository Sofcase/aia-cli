# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import asyncio
import os
import warnings
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from typing_extensions import Annotated

from aia import __version__
from aia.config.app_config import build_app_config
from aia.config.config_loader import get_log_config
from aia.config.defaults import AIA_HOME, ProviderCredentials, ensure_directories
from aia.core.events import SessionOutcome
from aia.ee.telemetry import TelemetryEmitter, load_config as load_telemetry_config
from aia.ee.cli.login import login_command
from aia.log import get_logger, setup_logging
from aia.ui.colors import PRIMARY
from aia.ui.headless_ui import ConsoleUI

# Suppress warnings at import time so CLI output is not polluted by third-party libs.
# setup_logging() re-enables warnings and routes them to log output when configured.
warnings.filterwarnings("ignore")

_log = get_logger("cli.main")


class AiaGroup(typer.core.TyperGroup):
    """Custom group that renders unified help with Rich panels."""

    def format_help(self, ctx, formatter) -> None:
        from aia.cli.headless import render_headless_help

        render_headless_help(Console())


app = typer.Typer(
    name="aia",
    help="AI Agent CLI with LangGraph orchestration",
    add_completion=False,
    cls=AiaGroup,
    context_settings={"help_option_names": ["--help", "-h"]},
)


def _has_any_service(creds: ProviderCredentials) -> bool:
    """Return True if any AI service (cloud key or Ollama URL) is configured."""
    return bool(
        creds.google_key
        or creds.openai_key
        or creds.anthropic_key
        or creds.openrouter_key
        or creds.ollama_url
    )


@app.command()
def login():
    """Authenticate via OAuth 2.0 device flow."""
    login_command()


@app.command()
def uninstall(
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation prompt.")] = False,
):
    """Remove aia CLI and clean up shell configuration."""
    import shutil
    import sys

    console = Console()
    install_dir = AIA_HOME

    if not install_dir.exists():
        console.print(f"[{PRIMARY}]aia[/{PRIMARY}] is not installed at {install_dir}")
        raise typer.Exit()

    if not yes:
        confirm = typer.confirm(
            f"This will remove {install_dir} and clean your shell config. Continue?"
        )
        if not confirm:
            console.print("Aborted.")
            raise typer.Exit()

    # Remove install directory
    shutil.rmtree(install_dir)
    console.print(f"✓ Removed {install_dir}")

    # Clean PATH entry from shell configs
    shell_configs = [
        Path.home() / ".bashrc",
        Path.home() / ".zshrc",
        Path.home() / ".profile",
    ]
    marker = str(install_dir / "venv" / "bin")
    cleaned = []
    for cfg in shell_configs:
        if not cfg.exists():
            continue
        lines = cfg.read_text().splitlines(keepends=True)
        filtered = [line for line in lines if marker not in line and line.strip() != "# aia"]
        if len(filtered) != len(lines):
            cfg.write_text("".join(filtered))
            cleaned.append(str(cfg))

    for path in cleaned:
        console.print(f"✓ Cleaned {path}")

    console.print(f"\n[{PRIMARY}]aia CLI has been uninstalled.[/{PRIMARY}]")
    console.print("Restart your terminal or run [bold]hash -r[/bold] to update your PATH.")
    sys.exit(0)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version_flag: Annotated[bool, typer.Option("--version", "-v", help="Show version")] = False,
    models_flag: Annotated[
        bool, typer.Option("--models", help="List available AI models.")
    ] = False,
    prompt: Annotated[
        Optional[str],
        typer.Option(
            "--prompt",
            "-p",
            help="Prompt to run headless. Omit to enter interactive mode.",
            show_default=False,
        ),
    ] = None,
    model: Annotated[
        Optional[str],
        typer.Option(
            "--model",
            "-m",
            help="Model ID to use. Defaults to the configured default model.",
            show_default=False,
        ),
    ] = None,
    input_file: Annotated[
        Optional[str],
        typer.Option(
            "--input",
            "-i",
            help="Input file with one prompt per line.",
        ),
    ] = None,
    output_file: Annotated[
        Optional[str],
        typer.Option(
            "--output",
            "-o",
            help="Output file for results (default: results.txt).",
        ),
    ] = None,
    yolo: Annotated[
        bool,
        typer.Option(
            "--yolo",
            help="Skip all confirmation prompts. Session-only — not saved to config.",
        ),
    ] = False,
    agent: Annotated[
        Optional[str],
        typer.Option(
            "--agent",
            "-a",
            help="Named agent to run. Searches .aia/agents/<name>.md then ~/.aia/agents/<name>.md.",
            show_default=False,
        ),
    ] = None,
):
    """
    AIA - Intelligent Agent Orchestration

    """
    log_cfg = get_log_config()
    setup_logging(
        level=log_cfg.get("level"),
        log_file=log_cfg.get("file"),
        log_format=log_cfg.get("format"),
    )
    _log.debug("aia version %s", __version__)

    app_cfg = build_app_config()
    if version_flag:
        console = Console()
        console.print(f"[{PRIMARY}]aia[/{PRIMARY}] CLI Version {__version__}", highlight=False)
        raise typer.Exit()

    if models_flag:
        from aia.cli.headless import show_models_list

        console = Console()
        show_models_list(console, app_cfg.creds)
        raise typer.Exit()

    if ctx.invoked_subcommand is not None:
        return

    ensure_directories()
    tui = ConsoleUI()
    console = Console()

    # Branding is rendered inside AiaApp.on_mount() for interactive mode.

    emitter = TelemetryEmitter(config=load_telemetry_config())
    for _w in emitter.startup_warnings:
        tui.show_warning(_w, title="Telemetry Configuration Warning")

    from aia.auth.preflight import run_preflight

    run_preflight(console, tui, app_cfg, emitter=emitter)

    creds = app_cfg.creds

    if input_file:
        from aia.cli.headless import run_batch_mode

        out = output_file or "results.txt"
        _log.debug("mode: batch, input=%s, output=%s", input_file, out)
        emitter.session_start(mode="batch", model="unknown", version=__version__, agent_name=agent)
        exit_code = asyncio.run(
            run_batch_mode(
                console, input_file, out, creds, model_id=model, yolo=yolo, emitter=emitter
            )
        )
        emitter.session_end(
            outcome="success" if exit_code == 0 else "error",
            total_turns=emitter.turn_number,
        )
        raise typer.Exit(exit_code)

    # Headless mode: explicit prompt or piped stdin
    if prompt is None and not os.isatty(0):
        import sys

        prompt = sys.stdin.read().strip()

    if prompt:
        from aia.cli.headless import run_headless_mode

        _log.debug("mode: headless")
        emitter.session_start(
            mode="headless", model="unknown", version=__version__, agent_name=agent
        )
        exit_code = asyncio.run(
            run_headless_mode(
                console, prompt, creds, model_id=model, yolo=yolo, agent_name=agent, emitter=emitter
            )
        )
        emitter.session_end(
            outcome="success" if exit_code == 0 else "error",
            total_turns=emitter.turn_number,
        )
        raise typer.Exit(exit_code)

    # No query — fall through to interactive mode
    _log.debug("mode: interactive")
    from aia.log import suppress_stderr_logging

    suppress_stderr_logging()
    emitter.session_start(mode="chat", model="unknown", version=__version__, agent_name=agent)

    from aia.core.directory_allowlist import DirectoryAllowlist
    from aia.ui.tui import AiaApp
    from aia.ui.session_ctrl import SessionController

    allowlist = DirectoryAllowlist()

    ctrl = SessionController(
        creds=creds,
        message_target=None,  # type: ignore[arg-type] — wired in AiaApp.on_mount
        yolo=yolo,
        agent_name=agent,
        model_id=model,
        allowlist=allowlist,
        emitter=emitter,
    )

    outcome: SessionOutcome = AiaApp(ctrl).run() or "user_exit"
    emitter.session_end(outcome=outcome, total_turns=emitter.turn_number)


if __name__ == "__main__":
    app()

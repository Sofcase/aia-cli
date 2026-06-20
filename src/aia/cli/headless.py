# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Headless/batch mode for non-interactive operations."""

import asyncio
import os
import time
from pathlib import Path
from typing import Callable, Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from httpx import ConnectError
from aia.config.defaults import ProviderCredentials
from aia.core.directory_allowlist import DirectoryAllowlist
from aia.core.dispatcher import AgentDispatcher
from aia.core.exceptions import ToolUnsupportedError
from aia.core.events import (
    EventBus,
    TokenEmitted,
    DirectoryChecked,
    SessionInitFailed,
    SessionStarted,
    ToolCallDecision,
    ToolCallRequested,
)
from aia.ee.telemetry.emitter import TelemetryEmitter
from aia.log import get_logger
from aia.ui.colors import PRIMARY
from aia.ui.headless_ui import (
    prompt_allow_directory,
    prompt_copy_action,
    prompt_edit_action,
    prompt_trash_action,
    prompt_write_action,
)

_log = get_logger("cli.headless")

# Maps tool name → Rich/TTY confirmation renderer for headless mode.
# This is the only place that ties core tool names to UI prompt functions.
_HEADLESS_PROMPT_FNS = {
    "append": prompt_edit_action,
    "write": prompt_write_action,
    "edit": prompt_edit_action,
    "copy": prompt_copy_action,
    "move_to_trash": prompt_trash_action,
}


# ---------------------------------------------------------------------------
# Directory access
# ---------------------------------------------------------------------------


def ensure_directory_allowed(
    folder: str,
    allowlist: DirectoryAllowlist,
    console: Console,
) -> bool:
    """Ensure the user has opted in to allow AIA to operate in *folder*."""
    abs_path = Path(folder).resolve()

    if allowlist.is_allowed(abs_path):
        _log.debug("Directory already allowed: %s", abs_path)
        return True

    decision = prompt_allow_directory(str(abs_path))

    if decision is None:
        console.print(
            f"[yellow]Directory access required.[/yellow] "
            f"Re-run [bold]aia[/bold] in an interactive terminal to grant access to "
            f"[bold]{abs_path}[/bold]."
        )
        _log.debug("No TTY available to prompt for directory access: %s", abs_path)
        return False
    elif decision == "remember":
        allowlist.allow(abs_path, persist=True)
        _log.debug("User allowed directory (persistent): %s", abs_path)
        return True
    elif decision == "yes":
        allowlist.allow(abs_path, persist=False)
        _log.debug("User allowed directory (session): %s", abs_path)
        return True
    else:
        console.print("[dim]Task cancelled — directory access not granted.[/dim]")
        _log.debug("User declined directory access: %s", abs_path)
        return False


# ---------------------------------------------------------------------------
# Help / model listing
# ---------------------------------------------------------------------------


def _build_options_panel() -> Panel:
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style=f"bold {PRIMARY}", no_wrap=True)
    table.add_column()
    table.add_row("--prompt  -p", "Prompt to run headless")
    table.add_row("--agent  -a", "Named agent to run")
    table.add_row("--model  -m", "Model ID override")
    table.add_row("--input  -i", "Input file for batch mode (one prompt per line)")
    table.add_row("--output  -o", "Output file for batch results (default: results.txt)")
    table.add_row("--models", "List available AI models")
    table.add_row("--version  -v", "Show version")
    table.add_row("--help  -h", "Show this message and exit.")
    return Panel(table, title="[bold]Options[/bold]", title_align="left", border_style="dim")


def _build_services_panel() -> Panel:
    services = Text()
    services.append("Cloud Services:\n", style="bold")
    services.append("  Google Gemini:     export GOOGLE_API_KEY='your-key'\n")
    services.append("  OpenAI GPT:        export OPENAI_API_KEY='your-key'\n")
    services.append("  Anthropic Claude:  export ANTHROPIC_API_KEY='your-key'\n")
    services.append("  Openrouter:        export OPENROUTER_API_KEY='your-key'\n")
    services.append("\n")
    services.append("Local Service:\n", style="bold")
    services.append("  Ollama:            export OLLAMA_BASE_URL='http://localhost:11434'\n")
    services.append("                     ollama serve\n")
    services.append("\n")
    services.append("Model Configuration:\n", style="bold")
    services.append("  Customize models:  ~/.aia/config.yaml\n")
    return Panel(
        services,
        title="[bold]Configure AI Services[/bold]",
        title_align="left",
        border_style="dim",
    )


def _render_usage_line(console: Console) -> None:
    usage = Text()
    usage.append("Usage: ", style="bold")
    usage.append("aia ", style=f"bold {PRIMARY}")
    usage.append("[OPTIONS] [COMMAND]")
    console.print()
    console.print(usage)
    console.print()
    console.print(" AI Agent CLI with LangGraph orchestration")
    console.print()


def render_headless_help(console: Console) -> None:
    """Render help for the CLI --help flag."""
    _render_usage_line(console)
    console.print(_build_options_panel())
    console.print(_build_services_panel())


def show_models_list(console: Console, creds: ProviderCredentials) -> None:
    """Print a grouped, read-only list of all available models."""
    from aia.core.models import get_available_models, Service

    available_models = get_available_models(creds)

    console.print()
    console.print("[bold]Available Models[/bold]\n")

    if not available_models:
        console.print("No AI services configured.")
        console.print(_build_services_panel())
        return

    service_groups: dict = {}
    for model in available_models:
        if model.service == Service.GOOGLE:
            label = "Google Gemini"
        elif model.service == Service.OLLAMA:
            label = "Ollama (Local)"
        else:
            label = model.service.value.title()
        service_groups.setdefault(label, []).append(model)

    for service_name, models in service_groups.items():
        table = Table(
            show_header=False,
            box=None,
            padding=(0, 2),
            title=f"[bold]{service_name}[/bold]",
            title_justify="left",
        )
        table.add_column(style=f"bold {PRIMARY}", no_wrap=True)
        table.add_column(style="dim", no_wrap=True)
        table.add_column()
        for m in models:
            table.add_row(m.id, m.service.value, m.description or "")
        console.print(table)
        console.print()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _run_single_query(
    session,
    query: str,
    cwd: str,
    yolo: bool,
    sub_name: str,
    on_token: Callable[[TokenEmitted], None],
    emitter: Optional[TelemetryEmitter],
) -> dict:
    """Run one query, emit turn lifecycle events, and return the streaming result.

    Owns subscription setup/teardown and all emitter turn calls so callers
    don't repeat the pattern.
    """
    if emitter:
        emitter.next_turn()
        emitter.turn_submitted(query)
    t0 = time.monotonic()

    def _handle_tool_call(event: ToolCallRequested) -> ToolCallDecision:
        if yolo:
            return ToolCallDecision(approved=True)
        from aia.core.tools import TOOL_REGISTRY

        tool_def = TOOL_REGISTRY.get(event.tool_name)
        if tool_def is None or not tool_def.confirm:
            return ToolCallDecision(approved=True)
        render_fn = _HEADLESS_PROMPT_FNS.get(event.tool_name)
        if render_fn is None:
            return ToolCallDecision(approved=True)
        return ToolCallDecision(approved=bool(render_fn(event.path, event.args)))

    session.bus.subscribe(TokenEmitted, on_token, name=f"{sub_name}.token")
    session.bus.subscribe_hook(ToolCallRequested, _handle_tool_call, name=f"{sub_name}.confirm")
    try:
        result = await session.run_streaming(
            task=query,
            directory_scope=cwd,
            directory_allowed=True,
        )
        if emitter:
            response = result.get("final_output") or ""
            tools_called = len(result.get("turn_execution_history") or [])
            emitter.llm_response(response)
            emitter.turn_completed(
                duration_ms=int((time.monotonic() - t0) * 1000),
                tools_called=tools_called,
            )
        return result
    except Exception as exc:
        if emitter:
            emitter.turn_failed(
                error_type=type(exc).__name__,
                duration_ms=int((time.monotonic() - t0) * 1000),
            )
        raise
    finally:
        session.bus.unsubscribe(f"{sub_name}.token")
        session.bus.unsubscribe(f"{sub_name}.confirm")


async def run_headless_mode(
    console: Console,
    query: str,
    creds: ProviderCredentials,
    model_id: str | None = None,
    yolo: bool = False,
    agent_name: str | None = None,
    emitter: Optional[TelemetryEmitter] = None,
) -> int:
    """
    Run a single query in headless mode and exit.

    Useful for:
    - One-shot commands: aia -p "What is 2+2?"
    - Piped input: echo "query" | aia
    - Batch processing scripts

    Args:
        console: Rich console for output
        query: The query to process
        creds: Provider credentials
        model_id: Optional model ID override

    Returns:
        Exit code (0 for success, 1 for error)
    """
    cwd = os.getcwd() + "/"
    allowlist = DirectoryAllowlist()
    bus = EventBus()
    if emitter:
        emitter.subscribe_to_bus(bus)
    loop = asyncio.get_running_loop()
    allowed = await loop.run_in_executor(
        None, lambda: ensure_directory_allowed(cwd, allowlist, console)
    )
    bus.emit(DirectoryChecked(path=cwd, allowed=allowed))
    if not allowed:
        return 1

    try:
        session = AgentDispatcher.create(
            creds, agent_name=agent_name, model_id=model_id, yolo=yolo, bus=bus
        )
    except ToolUnsupportedError as e:
        bus.emit(SessionInitFailed(reason=str(e)))
        console.print(f"Error: {str(e)}", style="red")
        return 1
    except ValueError as e:
        bus.emit(SessionInitFailed(reason=str(e)))
        console.print(f"Error: {str(e)}", style="red")
        return 1
    except Exception as e:
        _log.debug("Initialization error", exc_info=True)
        bus.emit(SessionInitFailed(reason=str(e)))
        console.print(f"Error: Could not connect to LLM: {str(e)}", style="red")
        return 1

    bus.emit(
        SessionStarted(
            agent_name=session.current_agent_name or "prime", model_id=session.current_model_id
        )
    )

    if yolo:
        console.print(
            "[bold yellow]⚡ YOLO mode active — all tool confirmation prompts are skipped.[/bold yellow]"
        )

    streamed_any = False

    def _handle_token(event: TokenEmitted) -> None:
        nonlocal streamed_any
        streamed_any = True
        console.print(event.content, end="")

    try:
        result = await _run_single_query(
            session, query, cwd, yolo, "headless", _handle_token, emitter
        )
        if streamed_any:
            console.print()  # trailing newline after streamed tokens
        else:
            console.print(result.get("final_output") or "")
        return 0
    except ToolUnsupportedError as e:
        console.print(f"Error: {str(e)}", style="red")
        return 1
    except ConnectError:
        _log.debug("Headless mode failed — connection refused", exc_info=True)
        console.print("No Service is configured for chat. Type aia --help for options.")
        return 1
    except Exception as e:
        _log.debug("Headless mode failed", exc_info=True)
        console.print(f"Error: {str(e)}", style="red")
        return 1


async def run_batch_mode(
    console: Console,
    input_file: str,
    output_file: str,
    creds: ProviderCredentials,
    model_id: str | None = None,
    yolo: bool = False,
    emitter: Optional[TelemetryEmitter] = None,
) -> int:
    """
    Process multiple queries from a file in batch mode.

    Args:
        console: Rich console for output
        input_file: Path to file with queries (one per line)
        output_file: Path to output file for responses
        creds: Provider credentials
        model_id: Optional model ID override

    Returns:
        Exit code (0 for success, 1 for error)
    """
    cwd = os.getcwd() + "/"
    allowlist = DirectoryAllowlist()
    bus = EventBus()
    if emitter:
        emitter.subscribe_to_bus(bus)
    loop = asyncio.get_running_loop()
    allowed = await loop.run_in_executor(
        None, lambda: ensure_directory_allowed(cwd, allowlist, console)
    )
    bus.emit(DirectoryChecked(path=cwd, allowed=allowed))
    if not allowed:
        return 1

    try:
        session = AgentDispatcher.create(creds, model_id=model_id, yolo=yolo, bus=bus)
    except Exception as e:
        _log.debug("Batch initialization error", exc_info=True)
        bus.emit(SessionInitFailed(reason=str(e)))
        console.print(f"Error: Could not connect to LLM: {str(e)}", style="red")
        return 1

    bus.emit(
        SessionStarted(
            agent_name=session.current_agent_name or "prime", model_id=session.current_model_id
        )
    )

    try:
        # Read queries
        with open(input_file, "r") as f:
            queries = [line.strip() for line in f if line.strip()]

        responses = []
        for i, query in enumerate(queries, 1):
            console.print(f"[dim]Processing query {i}/{len(queries)}...[/dim]")
            session.new_thread()
            token_buf: list[str] = []

            def _handle_token(event: TokenEmitted, _buf: list = token_buf) -> None:
                _buf.append(event.content)

            result = await _run_single_query(
                session, query, cwd, yolo, f"batch.{i}", _handle_token, emitter
            )
            response = "".join(token_buf) if token_buf else (result.get("final_output") or "")
            responses.append(f"Query {i}: {query}\n{response}\n\n")

        # Write output
        with open(output_file, "w") as f:
            f.writelines(responses)

        console.print(
            f"[green]\u2713[/green] Processed {len(queries)} queries \u2192 {output_file}"
        )
        return 0

    except FileNotFoundError:
        _log.debug("Batch input file not found: %s", input_file, exc_info=True)
        console.print(f"Error: Input file '{input_file}' not found", style="red")
        return 1
    except Exception as e:
        _log.debug("Batch mode failed", exc_info=True)
        console.print(f"Error: {str(e)}", style="red")
        return 1

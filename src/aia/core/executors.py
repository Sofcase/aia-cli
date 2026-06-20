# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from pathlib import Path
from typing import Optional
from rich.console import Console
from aia.core.security import SecurityManager
from aia.context.schema import AgentConfig
from aia.core.tools import TOOL_REGISTRY
from aia.core.events import (
    EventBus,
    ToolAttempted,
    ToolBlocked,
    ToolCancelled,
    ToolExecuted,
    ToolCallDecision,
    ToolCallRequested,
)
from aia.log import get_logger

_log = get_logger("core.executor")


def _tool_succeeded(output: str) -> bool:
    """Single definition of what constitutes a successful tool output.

    All tool implementations signal failure by returning a string that starts
    with the word 'Error'.  This function is the only place in the codebase
    that encodes that convention, so it can be updated in one location if the
    contract ever changes (e.g. to a typed ToolResult).
    """
    return not output.startswith("Error")


class ToolExecutor:
    """
    Enforces security policy and user confirmation before dispatching any tool call.

    The LLM emits intent (tool name + args). The harness validates, gates, then
    invokes. Tools are never called directly from anywhere else.

    Args:
        yolo: When True, skip all confirm gates (--yolo session flag). Never
              sourced from config files — must be passed explicitly at runtime.
    """

    def __init__(
        self,
        security: SecurityManager,
        config: AgentConfig,
        console: Optional[Console] = None,
        bus: Optional[EventBus] = None,
        yolo: bool = False,
    ):
        self.security = security
        self.config = config
        self.console = console or Console()
        self._bus = bus or EventBus()
        self.yolo = yolo
        if yolo:
            _log.warning("yolo mode active: all confirmation prompts will be skipped")

    def dispatch(self, tool_call: dict) -> dict:
        """
        Validate and execute a single tool call.

        Args:
            tool_call: {"id": str, "name": str, "args": dict}

        Returns:
            {"tool_call_id": str, "name": str, "output": str, "success": bool}
        """
        tool_id = tool_call.get("id", "unknown")
        name = tool_call.get("name", "")
        args = tool_call.get("args", {})
        _log.debug("tool dispatch: name=%s, args=%s", name, list(args.keys()))

        allowed, reason = self._validate(name, args)
        if not allowed:
            _log.debug("tool blocked: name=%s, reason=%s", name, reason)
            tool_def = TOOL_REGISTRY.get(name)
            path = next(
                (args[k] for k in ([tool_def.path_param] if tool_def else []) if k in args), None
            )
            operation = tool_def.operation if tool_def else "read"
            self._bus.emit(ToolBlocked(tool_name=name, reason=reason, operation=operation))
            return {
                "tool_call_id": tool_id,
                "name": name,
                "output": f"Blocked: {reason}",
                "success": False,
            }

        tool_def = TOOL_REGISTRY[name]
        operation = tool_def.operation
        path = args.get(tool_def.path_param)
        resolved_path = str(Path(path).resolve()) if path else name
        self._bus.emit(ToolAttempted(tool_name=name, operation=operation, path=resolved_path))
        if tool_def.confirm:
            if not self.yolo:
                decision = self._bus.emit_hook(
                    ToolCallRequested(tool_name=name, path=resolved_path, args=args),
                    default=ToolCallDecision(approved=False),
                )
                if not decision.approved:
                    cancelled_reason = decision.reason or "Cancelled by user"
                    self._bus.emit(
                        ToolCancelled(
                            tool_name=name,
                            path=resolved_path,
                            operation=operation,
                            reason=cancelled_reason,
                        )
                    )
                    reason = cancelled_reason
                    return {
                        "tool_call_id": tool_id,
                        "name": name,
                        "output": reason,
                        "success": False,
                    }

        output = self._invoke(name, args)
        success = _tool_succeeded(output)
        outcome = "executed" if success else "failed"
        _log.debug("tool result: name=%s, outcome=%s", name, outcome)
        self._bus.emit(
            ToolExecuted(tool_name=name, success=success, output=output, operation=operation)
        )
        return {"tool_call_id": tool_id, "name": name, "output": output, "success": success}

    def _validate(self, name: str, args: dict) -> tuple[bool, str]:
        """Check tool is registered, permitted, and all relevant paths are in scope."""
        if name not in TOOL_REGISTRY:
            return False, f"Unknown tool: {name}"

        tool_def = TOOL_REGISTRY[name]
        if not self.config.is_tool_allowed(name):
            return False, f"Tool '{name}' is not in the agent's allowed_tools list"

        for path, operation in self._paths_to_check(name, tool_def, args):
            allowed, reason = self.security.check_file_access(path, operation)
            if not allowed:
                return False, reason or "Path access denied"

        return True, ""

    def _paths_to_check(self, name: str, tool_def, args: dict) -> list[tuple[str, str]]:
        """Return (path, operation) pairs that must pass scope validation.

        copy has two independently validated paths (source=read,
        destination=write).  All other tools validate their single path_param,
        falling back to default_path when the argument was omitted.
        """
        if name == "copy":
            source = str(args.get("source", ""))
            destination = str(args.get("destination", ""))
            checks = []
            if source:
                checks.append((source, "read"))
            if destination:
                checks.append((destination, "write"))
            return checks

        path_arg = tool_def.path_param
        path = args.get(path_arg) if path_arg in args else tool_def.default_path
        if path is not None:
            return [(str(path), tool_def.operation)]
        return []

    def _invoke(self, name: str, args: dict) -> str:
        """Call the tool exclusively through the registry."""
        try:
            return TOOL_REGISTRY[name].fn.invoke(args)
        except Exception as exc:
            _log.warning("tool %r raised during invoke: %s", name, exc)
            return f"Error: {exc}"

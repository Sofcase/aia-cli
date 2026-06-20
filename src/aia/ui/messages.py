# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.


from __future__ import annotations

import asyncio
from typing import Any

from textual.message import Message


class SessionReady(Message):
    """Session initialised and ready to accept prompts."""

    def __init__(self, agent_name: str | None, model_id: str, model_info: Any | None) -> None:
        super().__init__()
        self.agent_name = agent_name
        self.model_id = model_id
        self.model_info = model_info


class SessionFailed(Message):
    """Session initialisation failed."""

    def __init__(self, reason: str) -> None:
        super().__init__()
        self.reason = reason


class TurnStarted(Message):
    """User prompt has been submitted; agent turn is beginning."""

    def __init__(self, prompt: str) -> None:
        super().__init__()
        self.prompt = prompt


class TokenReceived(Message):
    """A streamed text token from the agent."""

    def __init__(self, content: str) -> None:
        super().__init__()
        self.content = content


class ThinkingReceived(Message):
    """A streamed thinking/reasoning token from the agent."""

    def __init__(self, content: str) -> None:
        super().__init__()
        self.content = content


class ToolStarted(Message):
    """A tool call is about to be executed."""

    def __init__(self, tool_name: str, path: str | None, label: str) -> None:
        super().__init__()
        self.tool_name = tool_name
        self.path = path
        self.label = label


class ToolFinished(Message):
    """A tool call has completed."""

    def __init__(self, tool_name: str, label: str, success: bool, path: str | None = None) -> None:
        super().__init__()
        self.tool_name = tool_name
        self.label = label
        self.success = success
        self.path = path


class PermissionRequired(Message):
    """A tool requires explicit user approval before executing.

    The UI resolves this by calling SessionController.approve(future) or
    SessionController.deny(future) from an @on(PermissionRequired) handler.
    The future is the bridge between the Textual event loop and the LangGraph
    thread.
    """

    def __init__(
        self,
        tool_name: str,
        path: str | None,
        args: dict,
        future: asyncio.Future[bool],
    ) -> None:
        super().__init__()
        self.tool_name = tool_name
        self.path = path
        self.args = args
        self.future = future


class TurnComplete(Message):
    """Agent turn finished successfully."""

    def __init__(self, final_output: str, steps: list) -> None:
        super().__init__()
        self.final_output = final_output
        self.steps = steps


class TurnFailed(Message):
    """Agent turn raised an unhandled exception."""

    def __init__(self, error: str) -> None:
        super().__init__()
        self.error = error


class UsageUpdated(Message):
    """Token usage updated after an LLM call."""

    def __init__(self, input_tokens: int, context_window: int) -> None:
        super().__init__()
        self.input_tokens = input_tokens
        self.context_window = context_window


class DirectoryDenied(Message):
    """The agent attempted to access a directory that is not in the allowlist."""

    def __init__(self, path: str) -> None:
        super().__init__()
        self.path = path


class SubSessionStarted(Message):
    """A sub-agent session has been launched."""

    def __init__(self, session_id: str, name: str) -> None:
        super().__init__()
        self.session_id = session_id
        self.name = name


class SubSessionComplete(Message):
    """A sub-agent session completed successfully."""

    def __init__(self, session_id: str, name: str, output: str) -> None:
        super().__init__()
        self.session_id = session_id
        self.name = name
        self.output = output


class SubSessionFailed(Message):
    """A sub-agent session failed."""

    def __init__(self, session_id: str, name: str, error: str) -> None:
        super().__init__()
        self.session_id = session_id
        self.name = name
        self.error = error

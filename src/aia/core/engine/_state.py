# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""LangGraph internal runtime state.

This module is private to the engine sub-package.  Nothing outside
``aia.core.engine`` should import from here directly.
"""

import operator
from typing import Annotated, List, Optional, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages

from aia.core.models import ExecutionStep


class AgentState(TypedDict):
    """
    State managed by the LangGraph agent.

    This state is persisted across checkpoints and supports pause/resume.
    """

    # Core task
    task: str
    """The user's task/request"""

    # Planning
    plan: Optional[str]
    """Execution plan in natural language"""

    plan_steps: Optional[List[dict]]
    """Structured plan steps"""

    plan_approved: bool
    """Whether user approved the plan"""

    # Execution
    current_step: int
    """Current step being executed"""

    execution_history: Annotated[List[ExecutionStep], operator.add]
    """History of executed steps (appended to)"""

    # Context
    directory_scope: str
    """Working directory scope"""

    directory_allowed: bool
    """Whether the user has opted in to allow AIA to operate in directory_scope"""

    agent_context: str
    """Context from agent.md files"""

    # Checkpointing
    session_checkpoint_id: Optional[str]
    """Checkpoint identifier for pause/resume"""

    # Routing
    current_model: str
    """Currently active model"""

    # Results
    final_output: Optional[str]
    """Final result/output"""

    error: Optional[str]
    """Error message if task failed"""

    # Metadata
    messages: Annotated[List[BaseMessage], add_messages]
    """Conversation history — native LangChain message objects accumulated by add_messages"""

    pending_tool_calls: List[dict]
    """Structured tool calls emitted by the LLM awaiting harness dispatch: [{id, name, args}]"""

    tool_results: List[dict]
    """Results returned by the harness after dispatch: [{tool_call_id, name, output, success}]"""

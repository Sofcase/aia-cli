# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Engine contract — framework-agnostic application boundary.

These types define what AgentSession requires from an execution engine.
They are not user-facing and do not appear in CLI, config, or docs.

Concrete implementations live in submodules (e.g. engine.langgraph).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from aia.context.schema import AgentConfig
from aia.core.inference import InferenceConfig


@dataclass
class TurnRequest:
    """Parameters for a single agent turn."""

    task: str
    directory_scope: str = "./"
    directory_allowed: bool = False


@dataclass
class TurnResult:
    """Result of a single agent turn.

    ``state`` is the raw output dict produced by the engine and is passed
    directly to CLI callers (interactive.py, headless.py).  It contains at
    minimum ``final_output`` and ``turn_execution_history``.
    """

    state: dict = field(default_factory=dict)


@dataclass
class CompactResult:
    """Result of a context compaction operation."""

    message_count: int
    summary: str


class AgentEngine(ABC):
    """
    Abstract contract that every engine implementation must satisfy.

    AgentSession depends on this class exclusively — it never imports
    LangGraph or any concrete engine type.  Subclasses must implement
    every abstract method; Python raises TypeError at instantiation
    if any are missing.
    """

    @property
    @abstractmethod
    def current_model_id(self) -> str:
        """ID of the currently active model."""

    @property
    @abstractmethod
    def current_config(self) -> AgentConfig:
        """AgentConfig active for the current engine configuration."""

    @property
    @abstractmethod
    def inference_config(self) -> InferenceConfig:
        """Resolved inference configuration active for the current model."""

    @property
    @abstractmethod
    def unknown_tool_slugs(self) -> list[str]:
        """Tool slugs referenced in agent config that are not registered."""

    @abstractmethod
    def run(self, request: TurnRequest, thread_id: str) -> TurnResult:
        """Run a single turn synchronously."""

    @abstractmethod
    async def run_streaming(self, request: TurnRequest, thread_id: str) -> TurnResult:
        """Run a single turn with streaming events emitted on the bus."""

    @abstractmethod
    def compact_thread(self, thread_id: str) -> CompactResult:
        """Summarise conversation history and replace it with a single summary message."""

    @abstractmethod
    def switch_model(self, model_id: str) -> bool:
        """Switch to a different model.  Returns False if the model is unavailable."""

    @abstractmethod
    def reconfigure(self, config: AgentConfig) -> None:
        """Rebuild the engine with a new AgentConfig (e.g. after an agent switch)."""

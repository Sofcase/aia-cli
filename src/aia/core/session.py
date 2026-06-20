# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Agent session — owns the full lifecycle of one chat session."""

import uuid
from typing import Optional

from aia.config.defaults import ProviderCredentials
from aia.context.schema import AgentConfig
from aia.core.engine import AgentEngine, TurnRequest
from aia.core.engine.langgraph import LangGraphEngine
from aia.core.events import EventBus, UsageSampled
from aia.core.models import ModelInfo, get_model_by_id
from aia.core.routing import ModelRouter
from aia.log import get_logger

_log = get_logger("core.session")


class AgentSession:
    """
    Owns the full lifecycle of one chat session.

    Holds a ModelRouter, AgentEngine, and a stable thread_id.
    All I/O concerns (Rich, console, prompts) belong to the caller.

    Raises on construction failure — callers are responsible for catching
    and surfacing the error via their own UI layer.
    """

    def __init__(
        self,
        creds: ProviderCredentials,
        config: Optional[AgentConfig] = None,
        model_id: Optional[str] = None,
        yolo: bool = False,
        bus: Optional[EventBus] = None,
        _depth: int = 0,
    ) -> None:
        from aia.core.tools import make_spawn_tool

        router = ModelRouter(
            google_api_key=creds.google_key,
            openai_api_key=creds.openai_key,
            anthropic_api_key=creds.anthropic_key,
            openrouter_api_key=creds.openrouter_key,
            ollama_base_url=creds.ollama_url,
        )

        if model_id:
            if not router.set_current_model(model_id):
                raise ValueError(
                    f"Model '{model_id}' is not available. "
                    "Check the model ID and ensure the provider API key is configured."
                )

        if config is None:
            config = AgentConfig()

        bus = bus if bus is not None else EventBus()
        spawn_tool = make_spawn_tool(creds, _depth, bus=bus) if config.allow_subagents else None
        engine = LangGraphEngine(
            router=router,
            config=config,
            yolo=yolo,
            creds=creds,
            depth=_depth,
            bus=bus,
            spawn_tool=spawn_tool,
        )

        self._router = router
        self._engine: AgentEngine = engine
        self._thread_id = str(uuid.uuid4())
        self._depth = _depth
        self._creds = creds
        self._yolo = yolo
        self._last_token_usage: tuple[int, int] | None = None
        self.bus = bus
        bus.subscribe(UsageSampled, self._on_usage_sampled, name="session.usage")

        _log.debug(
            "session created: agent=%s, model=%s, thread=%s, depth=%d",
            config.name or "prime",
            router.current_model_id,
            self._thread_id,
            _depth,
        )

    def _on_usage_sampled(self, event: UsageSampled) -> None:
        self._last_token_usage = (event.input_tokens, event.context_window)

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    @property
    def silent_reasoning(self) -> bool:
        """True when the active model is OpenAI with reasoning enabled.

        OpenAI reasoning models do not stream thinking tokens — the inference
        happens silently.  The UI uses this flag to show a static indicator
        instead of the standard thinking panel.
        """
        from aia.core.models import Service, get_model_by_id

        model_info = get_model_by_id(self._router.current_model_id)
        if model_info is None or model_info.service != Service.OPENAI:
            return False
        return self._engine.inference_config.reasoning_level is not None

    def run(self, task: str, directory_scope: str = "./", directory_allowed: bool = False) -> dict:
        """Run a task and return the final state dict."""
        request = TurnRequest(
            task=task,
            directory_scope=directory_scope,
            directory_allowed=directory_allowed,
        )
        return self._engine.run(request, self._thread_id).state

    async def run_streaming(
        self,
        task: str,
        directory_scope: str = "./",
        directory_allowed: bool = False,
    ) -> dict:
        """Run a task with streaming and return the final state dict.

        Callers subscribe to self.bus before calling this method to receive
        TokenEmitted, ThinkingEmitted, ToolCallRequested, and other events.
        """
        request = TurnRequest(
            task=task,
            directory_scope=directory_scope,
            directory_allowed=directory_allowed,
        )
        return (await self._engine.run_streaming(request, self._thread_id)).state

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    def new_thread(self) -> None:
        """Reset the conversation by generating a new thread ID."""
        self._thread_id = str(uuid.uuid4())
        _log.debug("new thread started: %s", self._thread_id)

    def compact(self) -> dict:
        """Summarize conversation history and replace it with a single summary message.

        Returns:
            dict with keys: message_count (int), summary (str)

        Raises:
            RuntimeError if there is no history to compact or summarization fails.
        """
        result = self._engine.compact_thread(self._thread_id)
        return {"message_count": result.message_count, "summary": result.summary}

    def switch_model(self, model_id: str) -> bool:
        """
        Switch to a different model.

        Returns:
            True if the switch succeeded, False otherwise.

        Raises:
            ToolUnsupportedError: If the new model does not support tool use.
        """
        return self._engine.switch_model(model_id)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def current_model_id(self) -> str:
        """ID of the currently active model."""
        return self._engine.current_model_id

    @property
    def current_model_info(self) -> Optional[ModelInfo]:
        """ModelInfo for the currently active model, or None if not found."""
        return get_model_by_id(self._engine.current_model_id)

    def switch_agent(self, agent_name: Optional[str]) -> bool:
        """
        Reconfigure the engine to run a different agent.

        Resets the conversation thread since agent context changes.

        Args:
            agent_name: Named agent slug, or None for the default prime agent.

        Returns:
            True if the switch succeeded, False otherwise.
        """
        from aia.core.dispatcher import AgentDispatcher

        try:
            config = AgentDispatcher._resolve(agent_name if agent_name != "prime" else None)
            self._engine.reconfigure(config)
            self.new_thread()
            _log.debug("agent switched to %s", agent_name or "prime")
            return True
        except Exception:
            _log.warning("Failed to switch agent to %s", agent_name, exc_info=True)
            return False

    @property
    def current_agent_name(self) -> Optional[str]:
        """Display name of the currently active agent, or None if no agent is loaded."""
        return self._engine.current_config.name or None

    @property
    def unknown_tool_slugs(self) -> list[str]:
        """Tool names referenced in agent config that are not registered."""
        return self._engine.unknown_tool_slugs

    @property
    def resolved_skills(self) -> list:
        """Skills resolved for the current agent config."""
        return self._engine.current_config.resolved_skills

    @property
    def token_usage(self) -> tuple[int, int] | None:
        """Last known (input_tokens, context_window), or None if unavailable."""
        return self._last_token_usage

    def reset_token_usage(self) -> None:
        """Clear cached token usage so the context bar shows -- / -- until next LLM call."""
        self._last_token_usage = (0, 0)

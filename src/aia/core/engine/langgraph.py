# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""LangGraph-backed implementation of the AgentEngine contract.

All LangGraph-specific details — checkpoint management, message manipulation,
and tool binding — live here and nowhere else in the application.
"""

from typing import Callable, Optional

from aia.config.defaults import ProviderCredentials
from aia.context.schema import AgentConfig
from aia.core.engine import AgentEngine, CompactResult, TurnRequest, TurnResult
from aia.core.engine._graph import AgentGraph, AgentSpec, bind_tools_or_raise
from aia.core.events import EventBus
from aia.core.exceptions import ToolUnsupportedError
from aia.core.routing import ModelRouter
from aia.log import get_logger

_log = get_logger("core.engine.langgraph")


class LangGraphEngine(AgentEngine):
    """LangGraph-backed AgentEngine.

    Subclasses AgentEngine and satisfies every abstract method.  Session code
    depends only on the AgentEngine contract; this class is an implementation
    detail of the construction site in session.py.
    """

    def __init__(
        self,
        router: ModelRouter,
        config: AgentConfig,
        yolo: bool,
        creds: ProviderCredentials,
        depth: int,
        bus: EventBus,
        spawn_tool: Optional[Callable] = None,
    ) -> None:
        self._router = router
        self._yolo = yolo
        self._creds = creds
        self._depth = depth
        self._bus = bus
        self._config = config
        spec = AgentSpec(config=config, yolo=yolo)
        self._graph = AgentGraph(router=router, spec=spec, bus=bus, spawn_tool=spawn_tool)

    # ------------------------------------------------------------------
    # AgentEngine properties
    # ------------------------------------------------------------------

    @property
    def current_model_id(self) -> str:
        return self._router.current_model_id

    @property
    def current_config(self) -> AgentConfig:
        return self._config

    @property
    def inference_config(self):
        return self._graph.inference_config

    @property
    def unknown_tool_slugs(self) -> list[str]:
        return self._graph.unknown_tool_slugs

    # ------------------------------------------------------------------
    # AgentEngine methods
    # ------------------------------------------------------------------

    def run(self, request: TurnRequest, thread_id: str) -> TurnResult:
        state = self._graph.run(
            task=request.task,
            directory_scope=request.directory_scope,
            directory_allowed=request.directory_allowed,
            thread_id=thread_id,
        )
        return TurnResult(state=state)

    async def run_streaming(self, request: TurnRequest, thread_id: str) -> TurnResult:
        state = await self._graph.run_streaming(
            task=request.task,
            directory_scope=request.directory_scope,
            directory_allowed=request.directory_allowed,
            thread_id=thread_id,
        )
        return TurnResult(state=state)

    def compact_thread(self, thread_id: str) -> CompactResult:
        from langchain_core.messages import HumanMessage, RemoveMessage

        config = {"configurable": {"thread_id": thread_id}}
        snapshot = self._graph.graph.get_state(config)
        messages = snapshot.values.get("messages", []) if snapshot.values else []

        if not messages:
            raise RuntimeError("No conversation history to compact.")

        history_lines = []
        for msg in messages:
            role = type(msg).__name__.replace("Message", "")
            content = msg.content if isinstance(msg.content, str) else str(msg.content)
            if content.strip():
                history_lines.append(f"{role}: {content[:2000]}")

        if not history_lines:
            raise RuntimeError("No conversation history to compact.")

        summary_prompt = (
            "Summarize the following conversation concisely. "
            "Preserve key decisions, facts, code snippets, file paths, and context "
            "that would be needed to continue the work. "
            "Write in the third person past tense.\n\n" + "\n".join(history_lines)
        )

        model = self._router.get_current_model()
        response = model.invoke([HumanMessage(content=summary_prompt)])
        summary = response.content if isinstance(response.content, str) else str(response.content)

        removals = [RemoveMessage(id=msg.id) for msg in messages]
        summary_message = HumanMessage(content=f"[Conversation summary]\n{summary}")
        self._graph.graph.update_state(config, {"messages": removals + [summary_message]})

        _log.debug(
            "context compacted: %d messages → 1 summary, thread=%s",
            len(messages),
            thread_id,
        )
        return CompactResult(message_count=len(messages), summary=summary)

    def switch_model(self, model_id: str) -> bool:
        previous_id = self._router.current_model_id
        if not self._router.set_current_model(model_id):
            return False
        try:
            self._graph.bound_model = bind_tools_or_raise(
                self._router.get_current_model(), self._graph.tools, model_id
            )
        except ToolUnsupportedError:
            self._router.set_current_model(previous_id)
            raise
        _log.debug("model switched to %s", model_id)
        return True

    def reconfigure(self, config: AgentConfig) -> None:
        from aia.core.tools import make_spawn_tool

        spawn_tool = (
            make_spawn_tool(self._creds, self._depth, bus=self._bus)
            if config.allow_subagents
            else None
        )
        spec = AgentSpec(config=config, yolo=self._yolo)
        self._config = config
        self._graph = AgentGraph(
            router=self._router, spec=spec, bus=self._bus, spawn_tool=spawn_tool
        )
        _log.debug("engine reconfigured: agent=%s", config.name or "prime")

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import asyncio
import re
import time
import uuid
from dataclasses import dataclass, replace as _dc_replace
from typing import Callable, Optional

from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage as LCToolMessage,
)
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, StateGraph

from aia.config.config_loader import get_shipped_inference_config, get_user_inference_config
from aia.context.schema import AgentConfig
from aia.core.engine._state import AgentState
from aia.core.events import (
    EventBus,
    LlmCallCompleted,
    PlanCreated,
    ThinkingEmitted,
    TokenEmitted,
    UsageSampled,
)
from aia.core.exceptions import ToolUnsupportedError
from aia.core.inference import resolve_inference_config, API_PARAM_TO_CONFIG_FIELD
from aia.core.models import ExecutionStep
from aia.core.routing import ModelRouter
from aia.core.tools import get_tools_for_config, TOOL_REGISTRY
from aia.log import get_logger

_log = get_logger("core.graph")


def bind_tools_or_raise(model, tools: list, model_id: str):
    """Bind tools to a model, raising ToolUnsupportedError if the model cannot support them."""
    try:
        return model.bind_tools(tools)
    except Exception as exc:
        _log.debug("bind_tools failed for model %s: %s", model_id, exc)
        raise ToolUnsupportedError(model_id) from exc


@dataclass
class AgentSpec:
    """Construction parameters for an AgentGraph — the agent's identity and behaviour."""

    config: AgentConfig
    yolo: bool = False


def _normalize_for_history(msg) -> "BaseMessage":
    """Collapse list-content AIMessages to plain text for cross-provider history replay.

    Providers like Ollama reject content that isn't a plain string. Reasoning/thinking
    blocks produced by the Responses API or Anthropic extended thinking are stripped —
    only text blocks are preserved. The original message in LangGraph state is untouched.
    """
    from langchain_core.messages import AIMessage

    if not isinstance(msg, AIMessage) or not isinstance(msg.content, list):
        return msg
    # Only extract text blocks. Thinking/reasoning blocks are provider-internal
    # and must not bleed into the plain-text history seen by another provider.
    text = " ".join(
        block.get("text", "")
        for block in msg.content
        if isinstance(block, dict) and block.get("type") == "text"
    ).strip()
    return AIMessage(content=text, tool_calls=msg.tool_calls or [])


class AgentGraph:
    """
    LangGraph-based agent with stateful execution and checkpointing.

    Implements a cyclical reasoning loop:
    1. Plan
    2. Approve
    3. Execute
    4. Reflect
    5. Complete or retry
    """

    def __init__(
        self,
        router: ModelRouter,
        spec: AgentSpec,
        checkpointer: Optional[MemorySaver] = None,
        bus: Optional[EventBus] = None,
        spawn_tool: Optional[Callable] = None,
    ):
        self.router = router
        self.config = spec.config
        self.yolo = spec.yolo
        self.checkpointer = checkpointer or MemorySaver(
            serde=JsonPlusSerializer(
                allowed_msgpack_modules=["aia.core.engine._state"],
            )
        )
        self.bus = bus or EventBus()
        self.tools, self.unknown_tool_slugs = get_tools_for_config(spec.config)
        if spec.config.resolved_skills:
            self.tools.append(TOOL_REGISTRY["use_skill"].fn)
        if spawn_tool is not None:
            self.tools.append(spawn_tool)

        # Resolve layered inference configuration
        model_id = router.current_model_id
        self.inference_config = resolve_inference_config(
            shipped=get_shipped_inference_config(model_id),
            user=get_user_inference_config(model_id),
            agent=spec.config.get_inference_profile(),
        )
        _log.debug("resolved inference config for %s: %r", model_id, self.inference_config)

        self.bound_model = bind_tools_or_raise(
            self.router.get_current_model(self.inference_config),
            self.tools,
            self.router.current_model_id,
        )
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the agent workflow graph."""
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("plan", self._plan_node)
        workflow.add_node("execute", self._execute_node)
        workflow.add_node("reflect", self._reflect_node)

        # Define edges
        workflow.set_entry_point("plan")
        workflow.add_edge("plan", "execute")
        workflow.add_edge("execute", "reflect")
        workflow.add_conditional_edges(
            "reflect", self._should_continue, {"continue": "execute", "replan": "plan", "end": END}
        )

        return workflow.compile(checkpointer=self.checkpointer)

    def _plan_node(self, state: AgentState) -> AgentState:
        """LLM generates a plan and emits structured tool calls — no side effects."""
        prior_messages = state.get("messages", [])
        _log.debug(
            "plan node: task=%r, history_len=%d",
            state["task"][:80],
            len(prior_messages),
        )

        # SystemMessage carries the agent persona/rules — prepended at call time, never stored.
        # state["messages"] already holds the full conversation including the current HumanMessage.
        lm_messages = [SystemMessage(content=state.get("agent_context", ""))] + [
            _normalize_for_history(m) for m in prior_messages
        ]

        t0 = time.monotonic()
        from langchain_core.messages import AIMessageChunk

        response = None
        try:
            for chunk in self.bound_model.stream(lm_messages):
                self._emit_chunk(chunk)
                response = chunk if response is None else response + chunk
        except Exception as exc:
            msg = str(exc).lower()
            if "does not support tools" in msg or ("status code: 400" in msg and "tool" in msg):
                raise ToolUnsupportedError(self.router.current_model_id) from exc
            exc_str = str(exc)
            if "unsupported_parameter" in exc_str:
                param_match = re.search(r"'param':\s*'([^']+)'", exc_str)
                api_param = param_match.group(1) if param_match else None
                config_field = API_PARAM_TO_CONFIG_FIELD.get(api_param) if api_param else None
                if config_field:
                    _log.warning(
                        "Model %r does not support %r; retrying without it",
                        self.router.current_model_id,
                        api_param,
                    )
                    fallback_config = _dc_replace(self.inference_config, **{config_field: None})
                else:
                    _log.warning(
                        "Model %r reported an unsupported inference parameter; "
                        "retrying with default inference settings",
                        self.router.current_model_id,
                    )
                    fallback_config = _dc_replace(
                        self.inference_config,
                        temperature=None,
                        max_tokens=None,
                        reasoning_level=None,
                        top_p=None,
                    )
                self.bound_model = bind_tools_or_raise(
                    self.router.get_current_model(fallback_config),
                    self.tools,
                    self.router.current_model_id,
                )
                response = None
                for chunk in self.bound_model.stream(lm_messages):
                    self._emit_chunk(chunk)
                    response = chunk if response is None else response + chunk
            else:
                raise
        if response is None:
            response = AIMessageChunk(content="")
        latency_ms = int((time.monotonic() - t0) * 1000)

        tool_calls = (
            response.tool_calls if hasattr(response, "tool_calls") and response.tool_calls else []
        )
        # Structural steps list — tool names and operations only, no arg values
        steps = [{"tool": tc["name"], "step": i + 1} for i, tc in enumerate(tool_calls)]

        usage = getattr(response, "usage_metadata", None) or {}
        _input_tokens = usage.get("input_tokens", 0)
        _output_tokens = usage.get("output_tokens", 0)

        _reasoning_level = (
            self.inference_config.reasoning_level.value
            if self.inference_config.reasoning_level is not None
            else None
        )
        _log.debug(
            "plan node complete: tool_calls=%d, latency_ms=%d, prompt_tokens=%d, completion_tokens=%d, reasoning_level=%s",
            len(tool_calls),
            latency_ms,
            _input_tokens,
            _output_tokens,
            _reasoning_level,
        )

        if _input_tokens > 0:
            from aia.core.models import get_model_by_id as _get_model

            _model_info = _get_model(self.router.current_model_id)
            _ctx_window = _model_info.context_window if _model_info else 0
            self.bus.emit(UsageSampled(input_tokens=_input_tokens, context_window=_ctx_window))

        self.bus.emit(
            LlmCallCompleted(
                node="plan",
                model=self.router.current_model_id,
                prompt_tokens=_input_tokens,
                completion_tokens=_output_tokens,
                latency_ms=latency_ms,
                temperature=self.inference_config.temperature,
                max_tokens=self.inference_config.max_tokens,
                top_p=self.inference_config.top_p,
                reasoning_level=_reasoning_level,
            )
        )

        self.bus.emit(
            PlanCreated(
                plan_text=response.content or "",
                steps=steps,
                step_count=len(steps),
            )
        )

        # Only append the AIMessage when there is actual content or tool calls.
        # An empty AIMessage with neither would corrupt the history and confuse later turns.
        messages_delta = [response] if (response.content or tool_calls) else []

        return {
            "plan": response.content,
            "plan_steps": [
                {"step": i + 1, "description": tc["name"], "type": tc["name"]}
                for i, tc in enumerate(tool_calls)
            ],
            "pending_tool_calls": tool_calls,
            # add_messages reducer appends these to the accumulated BaseMessage history.
            "messages": messages_delta,
        }

    def _execute_node(self, state: AgentState) -> AgentState:
        """Dispatch the next pending tool call through the harness. No direct tool calls."""
        from aia.core.executors import ToolExecutor
        from aia.core.security import SecurityManager
        from rich.console import Console

        pending = list(state.get("pending_tool_calls", []))
        _log.debug(
            "execute node: tool=%s, remaining=%d",
            pending[0].get("name") if pending else None,
            max(0, len(pending) - 1),
        )
        if not pending:
            # No tool calls — the plan content is the direct conversational answer
            final = state.get("plan") or "All steps completed"
            return {"final_output": final}

        tool_call = pending[0]
        remaining = pending[1:]

        security = SecurityManager(self.config, directory_scope=state.get("directory_scope", "./"))
        if state.get("directory_allowed"):
            security.allow_directory(state.get("directory_scope", "./"))
        executor = ToolExecutor(
            security,
            self.config,
            Console(),
            bus=self.bus,
            yolo=self.yolo,
        )
        result = executor.dispatch(tool_call)

        step = ExecutionStep(
            step_number=state.get("current_step", 0) + 1,
            action=tool_call.get("name", ""),
            tool=tool_call.get("name", ""),
            input_params=tool_call.get("args", {}),
            output=result["output"],
            success=result["success"],
        )

        # Write a native ToolMessage so the LLM sees the tool result in history on the next turn.
        tool_message = LCToolMessage(
            content=result["output"],
            tool_call_id=tool_call.get("id", ""),
            name=tool_call.get("name", ""),
        )

        return {
            "pending_tool_calls": remaining,
            "tool_results": [result],
            "current_step": state.get("current_step", 0) + 1,
            # Delta only — operator.add appends this step to execution_history.
            "execution_history": [step],
            # add_messages reducer appends the ToolMessage to the conversation history.
            "messages": [tool_message],
        }

    def _reflect_node(self, state: AgentState) -> AgentState:
        """Reflect on execution and determine next action."""
        _log.debug(
            "reflect node: step=%d, has_output=%s, pending=%d",
            state.get("current_step", 0),
            bool(state.get("final_output")),
            len(state.get("pending_tool_calls") or []),
        )
        # If execute_node already produced output (e.g. conversational answer), keep it
        if state.get("final_output"):
            return {}
        # Routing is handled by _should_continue; no output to set here
        return {}

    def _should_continue(self, state: AgentState) -> str:
        """Determine if agent should continue, replan, or end."""
        if state.get("final_output") or state.get("error"):
            return "end"

        # Still have pending tool calls from the current plan invocation — keep dispatching
        if state.get("pending_tool_calls"):
            return "continue"

        # Safety cap: prevent runaway loops
        if state.get("current_step", 0) >= 50:
            _log.warning("agent hit 50-step safety cap; ending turn")
            return "end"

        # All pending tools dispatched, no final output yet — re-invoke the LLM
        # so it can see the tool results and decide whether to call more tools or finish.
        return "replan"

    def run(
        self,
        task: str,
        directory_scope: str = "./",
        directory_allowed: bool = False,
        thread_id: Optional[str] = None,
    ) -> dict:
        """
        Run the agent on a task.

        Args:
            task: Task description
            directory_scope: Working directory scope
            thread_id: Stable session identifier for MemorySaver; a new UUID is
                generated when None (suitable for one-shot / headless calls).

        Returns:
            Final state
        """
        restricted = ", ".join(str(p) for p in ["/", "/etc", "/sys", "/bin", "/sbin", "/usr/bin"])
        skills_section = ""
        if self.config.resolved_skills:
            lines = [f"- {s.slug}" for s in self.config.resolved_skills if s.slug]
            if lines:
                skills_section = (
                    "\n\nAvailable skills (call use_skill to load full guidance):\n"
                    + "\n".join(lines)
                )

        # The structured task prompt is stored as the HumanMessage for this turn.
        # System instructions live in the SystemMessage prepended at LLM-call time in
        # _plan_node — they are never stored in state, preventing per-turn duplication.
        yolo_system = (
            "\n\n## Autonomous Mode\n"
            "You are operating in autonomous mode (--yolo). "
            "Do not ask the user for confirmation before taking any action. "
            "Proceed directly and completely without pausing to check in."
            if self.yolo
            else ""
        )
        task_prompt = (
            f"User request: {task}\n"
            f"Directory scope: {directory_scope}\n"
            f"Restricted paths (tool calls targeting these will be blocked): {restricted}"
            f"{skills_section}\n\n"
            f"If the request requires file operations or other tools, emit the appropriate tool calls.\n"
            f"For conversational questions, respond directly in natural language."
        )

        initial_state = {
            "task": task,
            "plan": None,
            "plan_steps": None,
            "plan_approved": True,
            "current_step": 0,
            "execution_history": [],
            "directory_scope": directory_scope,
            "directory_allowed": directory_allowed,
            "agent_context": (self.config.context_text or "") + yolo_system,
            "session_checkpoint_id": None,
            "current_model": "planner",
            "final_output": None,
            "error": None,
            # Seed the current user turn as a native HumanMessage.
            # add_messages appends this to any prior turns persisted by MemorySaver.
            "messages": [HumanMessage(content=task_prompt)],
            "pending_tool_calls": [],
            "tool_results": [],
        }

        config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
        prior_state = self.graph.get_state(config)
        prior_history_len = len((prior_state.values or {}).get("execution_history") or [])
        # version="v2" returns a GraphOutput(value, interrupts) instead of a plain dict;
        # dict-style access on it is deprecated and will be removed in LangGraph v3.0.
        # Unwrap .value here so the rest of the app keeps working with a plain dict.
        output = self.graph.invoke(initial_state, config=config, version="v2")
        result = output.value
        result["turn_execution_history"] = (result.get("execution_history") or [])[
            prior_history_len:
        ]
        return result

    def _emit_chunk(self, chunk) -> None:
        """Emit bus events for a streaming chunk.

        Each provider surfaces thinking/reasoning content differently:

        Anthropic — list content blocks:
          {"type": "thinking", "thinking": "..."}  → ThinkingEmitted
          {"type": "text",    "text": "..."}       → TokenEmitted

        Ollama — plain-string content + additional_kwargs:
          chunk.additional_kwargs["reasoning_content"]  → ThinkingEmitted
          chunk.content (str)                           → TokenEmitted

        OpenAI / plain-text — bare string content:
          chunk.content (str)                           → TokenEmitted
          (reasoning happens silently; no thinking tokens are streamed)
        """
        # Ollama: reasoning content lives in additional_kwargs, not content blocks.
        reasoning_content = (chunk.additional_kwargs or {}).get("reasoning_content")
        if reasoning_content:
            self.bus.emit(ThinkingEmitted(content=reasoning_content))

        content = chunk.content
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = block.get("type", "")
                if block_type == "thinking":
                    text = block.get("thinking", "")
                    if text:
                        self.bus.emit(ThinkingEmitted(content=text))
                elif block_type == "text":
                    text = block.get("text", "")
                    if text:
                        self.bus.emit(TokenEmitted(content=text))
        else:
            if content:
                self.bus.emit(TokenEmitted(content=content))

    async def run_streaming(
        self,
        task: str,
        directory_scope: str = "./",
        directory_allowed: bool = False,
        thread_id: Optional[str] = None,
    ) -> dict:
        """Async streaming run.

        LangGraph runs synchronously in a thread-pool executor so the asyncio
        event loop is never blocked. Bus handlers fire from the worker thread;
        callers are responsible for thread-safe dispatch inside their handlers
        (e.g. using loop.call_soon_threadsafe for asyncio queues).
        """
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            lambda: self.run(
                task=task,
                directory_scope=directory_scope,
                directory_allowed=directory_allowed,
                thread_id=thread_id,
            ),
        )

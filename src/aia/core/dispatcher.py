# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Agent dispatcher — centralizes agent creation and enforces sub-agent depth limits."""

from typing import Optional

from aia.config.defaults import ProviderCredentials
from aia.core.events import EventBus
from aia.context.loader import (
    list_available_skills,
    load_named_agent,
    load_named_skill,
    load_project_agent_md,
)
from aia.context.prompts import load_base_prompt, load_prime_config
from aia.context.schema import AgentConfig
from aia.log import get_logger

_log = get_logger("core.dispatcher")

MAX_SUB_AGENT_DEPTH = 1


class SubAgentDepthError(Exception):
    """Raised when a sub-agent attempts to spawn another sub-agent."""


class AgentDispatcher:
    """Centralizes AgentSession construction with agent resolution and depth enforcement."""

    @staticmethod
    def create(
        creds: ProviderCredentials,
        agent_name: Optional[str] = None,
        model_id: Optional[str] = None,
        yolo: bool = False,
        bus: Optional[EventBus] = None,
        _depth: int = 0,
    ) -> "AgentSession":  # type: ignore[name-defined]  # noqa: F821
        """
        Construct an AgentSession for the named or default agent.

        Args:
            creds: Provider credentials.
            agent_name: Named agent to load. None loads the default agent.md.
            model_id: Model override (CLI flag wins over agent file).
            yolo: Skip confirmation prompts.
            _depth: Internal depth counter — never a CLI flag or agent.md option.

        Returns:
            A ready AgentSession.

        Raises:
            SubAgentDepthError: If _depth exceeds MAX_SUB_AGENT_DEPTH.
            ValueError: If agent_name is given but no matching file is found.
        """
        if _depth > MAX_SUB_AGENT_DEPTH:
            raise SubAgentDepthError("Sub-agents cannot spawn sub-agents.")

        config = AgentDispatcher._resolve(agent_name)
        _log.debug(
            "dispatcher.create: agent=%r, model=%r, depth=%d",
            agent_name,
            model_id or config.model,
            _depth,
        )

        from aia.core.session import AgentSession

        return AgentSession(
            creds,
            config=config,
            model_id=model_id or config.model,
            yolo=yolo,
            bus=bus,
            _depth=_depth,
        )

    @staticmethod
    def _resolve(agent_name: Optional[str]) -> AgentConfig:
        """Resolve agent config (prime or named), prepend base prompt, then resolve skills."""
        base = load_base_prompt()

        if agent_name is None:
            config = load_prime_config()
            # Return a copy so the module-level cache is never mutated
            import copy

            config = copy.copy(config)
        else:
            config = load_named_agent(agent_name)

        config.context_text = f"{base}\n\n{config.context_text}".strip()

        project_context = load_project_agent_md()
        if project_context:
            config.context_text = f"{config.context_text}\n\n{project_context}".strip()
            _log.debug("dispatcher: appended project AGENT.md context")

        if config.discover_skills:
            resolved = list_available_skills()
            _log.debug("dispatcher: discovered %d skills", len(resolved))
        else:
            resolved = []
            for slug in config.skills:
                try:
                    resolved.append(load_named_skill(slug))
                except ValueError:
                    _log.warning("dispatcher: skill '%s' not found — skipping", slug)
        config.resolved_skills = resolved
        return config

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from typing import Optional, List
from dataclasses import dataclass, field

from aia.core.inference import AgentInferenceProfile, ModelProfile, ThinkingEffort


@dataclass
class SkillConfig:
    """Configuration loaded from a skills/<slug>/SKILL.md file."""

    slug: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    source_file: Optional[str] = None


@dataclass
class AgentConfig:
    """
    Configuration loaded from agent.md / *.agent.md files.

    Supports YAML frontmatter with permissions and context text.
    """

    # Identity
    name: str = ""
    description: str = ""
    model: Optional[str] = None

    # Permissions — list of tool slugs (e.g. "read", "write", "move_to_trash")
    allowed_tools: List[str] = field(default_factory=list)
    allow_subagents: bool = False

    # Skills — slugs declared in frontmatter; resolved at dispatch time
    skills: List[str] = field(default_factory=list)
    resolved_skills: List[SkillConfig] = field(default_factory=list)
    discover_skills: bool = False

    # Inference intent — agent-facing aliases over canonical tuning knobs
    model_profile: Optional[ModelProfile] = None
    thinking_effort: Optional[ThinkingEffort] = None

    # Context
    context_text: str = ""

    # Metadata
    source_file: Optional[str] = None
    is_global: bool = False

    def is_tool_allowed(self, tool: str) -> bool:
        """Check if a tool slug is in the allowed list."""
        return tool in self.allowed_tools

    def get_inference_profile(self) -> AgentInferenceProfile:
        """Return the agent's inference intent as a typed AgentInferenceProfile."""
        return AgentInferenceProfile(
            model_profile=self.model_profile,
            thinking_effort=self.thinking_effort,
        )

    def merge_with(self, other: "AgentConfig") -> "AgentConfig":
        """
        Merge this config with another (for hierarchical configs).

        More specific (local) configs override global ones.
        """
        merged_tools = list(dict.fromkeys(self.allowed_tools + other.allowed_tools))
        merged_skills = list(dict.fromkeys(self.skills + other.skills))
        return AgentConfig(
            name=other.name or self.name,
            description=other.description or self.description,
            model=other.model or self.model,
            allowed_tools=merged_tools if merged_tools else self.allowed_tools,
            allow_subagents=other.allow_subagents or self.allow_subagents,
            discover_skills=other.discover_skills or self.discover_skills,
            skills=merged_skills,
            resolved_skills=[],
            model_profile=(
                other.model_profile if other.model_profile is not None else self.model_profile
            ),
            thinking_effort=(
                other.thinking_effort if other.thinking_effort is not None else self.thinking_effort
            ),
            context_text=f"{self.context_text}\n\n{other.context_text}".strip(),
            source_file=other.source_file,
            is_global=False,
        )

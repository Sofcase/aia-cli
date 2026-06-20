# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.


from dataclasses import dataclass
from enum import Enum
from typing import Mapping, TypeVar

T = TypeVar("T")


class ReasoningLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"


class ModelProfile(str, Enum):
    DETERMINISTIC = "deterministic"
    BALANCED = "balanced"
    CREATIVE = "creative"


class ThinkingEffort(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"


MODEL_PROFILE_TO_TEMPERATURE: Mapping[ModelProfile, float] = {
    ModelProfile.DETERMINISTIC: 0.1,
    ModelProfile.BALANCED: 0.3,
    ModelProfile.CREATIVE: 0.7,
}

THINKING_EFFORT_TO_REASONING_LEVEL: Mapping[ThinkingEffort, ReasoningLevel] = {
    ThinkingEffort.LOW: ReasoningLevel.LOW,
    ThinkingEffort.MEDIUM: ReasoningLevel.MEDIUM,
    ThinkingEffort.HIGH: ReasoningLevel.HIGH,
    ThinkingEffort.XHIGH: ReasoningLevel.XHIGH,
}


@dataclass(frozen=True)
class InferenceConfig:
    """Canonical runtime inference configuration. None means unset — provider default applies."""

    temperature: float | None = None
    max_tokens: int | None = None
    reasoning_level: ReasoningLevel | None = None
    top_p: float | None = None


# Maps API-level parameter names to InferenceConfig field names.
API_PARAM_TO_CONFIG_FIELD: Mapping[str, str] = {
    "top_p": "top_p",
    "temperature": "temperature",
    "max_tokens": "max_tokens",
    "reasoning_effort": "reasoning_level",
}


@dataclass(frozen=True)
class AgentInferenceProfile:
    """Agent-facing behavioral intent parsed from agent.md frontmatter."""

    model_profile: ModelProfile | None = None
    thinking_effort: ThinkingEffort | None = None


def first_non_none(*values: T | None) -> T | None:
    """Return the first non-None value, or None if all are None."""
    for v in values:
        if v is not None:
            return v
    return None


def resolve_inference_config(
    shipped: InferenceConfig,
    user: InferenceConfig,
    agent: AgentInferenceProfile,
) -> InferenceConfig:
    """
    Resolve final InferenceConfig from all configuration layers.

    Precedence from highest to lowest:
    1. agent.md  (model_profile → temperature, thinking_effort → reasoning_level)
    2. aia-config.yaml  (user)
    3. models.yaml  (shipped)
    4. provider defaults  (None — not set here)

    Per-knob resolution: a layer only overrides a knob it explicitly sets.
    Unset knobs (None) inherit from the next lower layer.
    """
    agent_temperature = (
        MODEL_PROFILE_TO_TEMPERATURE.get(agent.model_profile)
        if agent.model_profile is not None
        else None
    )
    agent_reasoning = (
        THINKING_EFFORT_TO_REASONING_LEVEL.get(agent.thinking_effort)
        if agent.thinking_effort is not None
        else None
    )

    return InferenceConfig(
        temperature=first_non_none(agent_temperature, user.temperature, shipped.temperature),
        max_tokens=first_non_none(user.max_tokens, shipped.max_tokens),
        reasoning_level=first_non_none(
            agent_reasoning, user.reasoning_level, shipped.reasoning_level
        ),
        top_p=first_non_none(user.top_p, shipped.top_p),
    )

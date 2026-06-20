# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for layered model tuning — resolution, mapping constants, and capability filtering."""

from aia.core.inference import (
    AgentInferenceProfile,
    InferenceConfig,
    MODEL_PROFILE_TO_TEMPERATURE,
    ModelProfile,
    ReasoningLevel,
    THINKING_EFFORT_TO_REASONING_LEVEL,
    ThinkingEffort,
    first_non_none,
    resolve_inference_config,
)

# ---------------------------------------------------------------------------
# first_non_none
# ---------------------------------------------------------------------------


class TestFirstNonNone:
    def test_returns_first_non_none(self):
        assert first_non_none(1, 2, 3) == 1

    def test_skips_none_values(self):
        assert first_non_none(None, None, 7) == 7

    def test_all_none_returns_none(self):
        assert first_non_none(None, None, None) is None

    def test_single_value(self):
        assert first_non_none(42) == 42

    def test_single_none(self):
        assert first_non_none(None) is None

    def test_first_wins_when_multiple_non_none(self):
        assert first_non_none(None, 0.3, 0.7) == 0.3


# ---------------------------------------------------------------------------
# MODEL_PROFILE_TO_TEMPERATURE
# ---------------------------------------------------------------------------


class TestModelProfileToTemperature:
    def test_deterministic_maps_to_0_1(self):
        assert MODEL_PROFILE_TO_TEMPERATURE[ModelProfile.DETERMINISTIC] == 0.1

    def test_balanced_maps_to_0_3(self):
        assert MODEL_PROFILE_TO_TEMPERATURE[ModelProfile.BALANCED] == 0.3

    def test_creative_maps_to_0_7(self):
        assert MODEL_PROFILE_TO_TEMPERATURE[ModelProfile.CREATIVE] == 0.7

    def test_all_profiles_covered(self):
        for profile in ModelProfile:
            assert profile in MODEL_PROFILE_TO_TEMPERATURE


# ---------------------------------------------------------------------------
# THINKING_EFFORT_TO_REASONING_LEVEL
# ---------------------------------------------------------------------------


class TestThinkingEffortToReasoningLevel:
    def test_low_maps_to_low(self):
        assert THINKING_EFFORT_TO_REASONING_LEVEL[ThinkingEffort.LOW] == ReasoningLevel.LOW

    def test_medium_maps_to_medium(self):
        assert THINKING_EFFORT_TO_REASONING_LEVEL[ThinkingEffort.MEDIUM] == ReasoningLevel.MEDIUM

    def test_high_maps_to_high(self):
        assert THINKING_EFFORT_TO_REASONING_LEVEL[ThinkingEffort.HIGH] == ReasoningLevel.HIGH

    def test_xhigh_maps_to_xhigh(self):
        assert THINKING_EFFORT_TO_REASONING_LEVEL[ThinkingEffort.XHIGH] == ReasoningLevel.XHIGH

    def test_all_efforts_covered(self):
        for effort in ThinkingEffort:
            assert effort in THINKING_EFFORT_TO_REASONING_LEVEL


# ---------------------------------------------------------------------------
# Enum consistency
# ---------------------------------------------------------------------------


class TestEnumValues:
    def test_reasoning_level_values_are_lowercase(self):
        for member in ReasoningLevel:
            assert member.value == member.value.lower(), f"{member} has non-lowercase value"

    def test_thinking_effort_values_are_lowercase(self):
        for member in ThinkingEffort:
            assert member.value == member.value.lower(), f"{member} has non-lowercase value"

    def test_xhigh_string_value(self):
        assert ReasoningLevel.XHIGH.value == "xhigh"
        assert ThinkingEffort.XHIGH.value == "xhigh"


# ---------------------------------------------------------------------------
# resolve_inference_config — spec Section 13 examples
# ---------------------------------------------------------------------------

_EMPTY_AGENT = AgentInferenceProfile()


class TestResolveInferenceConfig:
    # 13.1 — Inherit From Shipped Model
    def test_inherits_from_shipped_when_user_and_agent_unset(self):
        shipped = InferenceConfig(temperature=0.2)
        user = InferenceConfig()
        result = resolve_inference_config(shipped, user, _EMPTY_AGENT)
        assert result.temperature == 0.2

    # 13.2 — User Override Wins
    def test_user_overrides_shipped_temperature(self):
        shipped = InferenceConfig(temperature=0.2)
        user = InferenceConfig(temperature=0.4)
        result = resolve_inference_config(shipped, user, _EMPTY_AGENT)
        assert result.temperature == 0.4

    # 13.3 — Agent Override Wins (deterministic)
    def test_agent_deterministic_overrides_user_and_shipped(self):
        shipped = InferenceConfig(temperature=0.2)
        user = InferenceConfig(temperature=0.4)
        agent = AgentInferenceProfile(model_profile=ModelProfile.DETERMINISTIC)
        result = resolve_inference_config(shipped, user, agent)
        assert result.temperature == 0.1

    # 13.4 — Balanced Is Explicit
    def test_agent_balanced_is_explicit_not_inherited(self):
        shipped = InferenceConfig(temperature=0.2)
        user = InferenceConfig(temperature=0.4)
        agent = AgentInferenceProfile(model_profile=ModelProfile.BALANCED)
        result = resolve_inference_config(shipped, user, agent)
        assert result.temperature == 0.3

    # 13.5 — Reasoning Override
    def test_agent_thinking_effort_overrides_shipped_reasoning(self):
        shipped = InferenceConfig(reasoning_level=ReasoningLevel.MEDIUM)
        user = InferenceConfig()
        agent = AgentInferenceProfile(thinking_effort=ThinkingEffort.HIGH)
        result = resolve_inference_config(shipped, user, agent)
        assert result.reasoning_level == ReasoningLevel.HIGH

    # 13.6 — Non-Agent Knobs Keep Inheriting
    def test_max_tokens_not_set_by_agent(self):
        shipped = InferenceConfig(max_tokens=4096)
        user = InferenceConfig(max_tokens=2048)
        agent = AgentInferenceProfile(model_profile=ModelProfile.CREATIVE)
        result = resolve_inference_config(shipped, user, agent)
        assert result.max_tokens == 2048

    def test_max_tokens_inherits_from_shipped_when_user_unset(self):
        shipped = InferenceConfig(max_tokens=4096)
        user = InferenceConfig()
        result = resolve_inference_config(shipped, user, _EMPTY_AGENT)
        assert result.max_tokens == 4096

    def test_top_p_user_overrides_shipped(self):
        shipped = InferenceConfig(top_p=0.95)
        user = InferenceConfig(top_p=0.9)
        result = resolve_inference_config(shipped, user, _EMPTY_AGENT)
        assert result.top_p == 0.9

    def test_all_unset_returns_all_none(self):
        result = resolve_inference_config(InferenceConfig(), InferenceConfig(), _EMPTY_AGENT)
        assert result.temperature is None
        assert result.max_tokens is None
        assert result.reasoning_level is None
        assert result.top_p is None

    def test_agent_creative_temperature(self):
        result = resolve_inference_config(
            InferenceConfig(),
            InferenceConfig(),
            AgentInferenceProfile(model_profile=ModelProfile.CREATIVE),
        )
        assert result.temperature == 0.7

    def test_agent_xhigh_thinking_effort(self):
        result = resolve_inference_config(
            InferenceConfig(),
            InferenceConfig(),
            AgentInferenceProfile(thinking_effort=ThinkingEffort.XHIGH),
        )
        assert result.reasoning_level == ReasoningLevel.XHIGH

    def test_partial_agent_profile_does_not_block_other_inheritance(self):
        # Agent sets only thinking_effort; temperature still inherits from shipped
        shipped = InferenceConfig(temperature=0.2, reasoning_level=ReasoningLevel.LOW)
        user = InferenceConfig()
        agent = AgentInferenceProfile(thinking_effort=ThinkingEffort.HIGH)
        result = resolve_inference_config(shipped, user, agent)
        assert result.temperature == 0.2
        assert result.reasoning_level == ReasoningLevel.HIGH


# ---------------------------------------------------------------------------
# Reasoning level translation constants (tested via routing)
# ---------------------------------------------------------------------------


class TestReasoningTranslationConstants:
    def test_anthropic_budget_covers_all_levels(self):
        from aia.core.inference_adapter import ANTHROPIC_REASONING_BUDGET

        for level in ReasoningLevel:
            assert level in ANTHROPIC_REASONING_BUDGET

    def test_anthropic_budget_increases_with_level(self):
        from aia.core.inference_adapter import ANTHROPIC_REASONING_BUDGET

        budgets = [ANTHROPIC_REASONING_BUDGET[level] for level in ReasoningLevel]
        assert budgets == sorted(budgets)

    def test_openai_responses_covers_all_levels(self):
        from aia.core.inference_adapter import OPENAI_RESPONSES_REASONING

        for level in ReasoningLevel:
            assert level in OPENAI_RESPONSES_REASONING

    def test_openai_responses_values_are_valid_dicts(self):
        from aia.core.inference_adapter import OPENAI_RESPONSES_REASONING

        valid = {"low", "medium", "high"}
        for level, reasoning in OPENAI_RESPONSES_REASONING.items():
            assert isinstance(reasoning, dict), f"{level} should map to a dict"
            assert reasoning.get("effort") in valid, f"{level} maps to invalid effort {reasoning!r}"

    def test_openai_responses_xhigh_maps_to_high(self):
        from aia.core.inference_adapter import OPENAI_RESPONSES_REASONING

        assert OPENAI_RESPONSES_REASONING[ReasoningLevel.XHIGH] == {"effort": "high"}

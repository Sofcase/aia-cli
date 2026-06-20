# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for AgentDispatcher — depth enforcement and agent resolution."""

import pytest
from unittest.mock import MagicMock, patch

from aia.config.defaults import ProviderCredentials
from aia.context.schema import AgentConfig, SkillConfig
from aia.core.dispatcher import AgentDispatcher, SubAgentDepthError, MAX_SUB_AGENT_DEPTH


def _creds():
    return ProviderCredentials(
        google_key="fake-key",
        openai_key=None,
        anthropic_key=None,
        openrouter_key=None,
        ollama_url=None,
    )


def _fake_config(name="prime", skills=None, discover_skills=False):
    return AgentConfig(
        name=name,
        description="Test agent",
        allowed_tools=["read"],
        context_text="Test context",
        skills=skills or [],
        discover_skills=discover_skills,
    )


# ---------------------------------------------------------------------------
# Depth enforcement
# ---------------------------------------------------------------------------


def test_depth_at_max_is_allowed():
    """A call at exactly MAX_SUB_AGENT_DEPTH must not raise."""
    with (
        patch.object(AgentDispatcher, "_resolve", return_value=_fake_config()),
        patch("aia.core.session.AgentSession", return_value=MagicMock()),
    ):
        # depth == MAX_SUB_AGENT_DEPTH should succeed
        AgentDispatcher.create(_creds(), _depth=MAX_SUB_AGENT_DEPTH)


def test_depth_exceeding_max_raises_sub_agent_depth_error():
    """A call with _depth > MAX_SUB_AGENT_DEPTH raises SubAgentDepthError."""
    with pytest.raises(SubAgentDepthError):
        AgentDispatcher.create(_creds(), _depth=MAX_SUB_AGENT_DEPTH + 1)


def test_sub_agent_depth_error_is_raised_before_resolve():
    """_resolve must never be called when depth is exceeded."""
    with patch.object(AgentDispatcher, "_resolve") as mock_resolve:
        with pytest.raises(SubAgentDepthError):
            AgentDispatcher.create(_creds(), _depth=MAX_SUB_AGENT_DEPTH + 1)
    mock_resolve.assert_not_called()


# ---------------------------------------------------------------------------
# _resolve — prime agent path
# ---------------------------------------------------------------------------


def test_resolve_prime_uses_load_prime_config():
    """When agent_name is None, _resolve calls load_prime_config."""
    prime_cfg = _fake_config("prime")
    with (
        patch("aia.core.dispatcher.load_prime_config", return_value=prime_cfg) as mock_prime,
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
        patch("aia.core.dispatcher.list_available_skills", return_value=[]),
    ):
        result = AgentDispatcher._resolve(None)

    mock_prime.assert_called_once()
    assert result.name == "prime"


def test_resolve_prepends_base_prompt_to_context():
    """_resolve must concatenate the base prompt with the agent's context_text."""
    prime_cfg = _fake_config()
    prime_cfg.context_text = "agent-specific context"
    with (
        patch("aia.core.dispatcher.load_prime_config", return_value=prime_cfg),
        patch("aia.core.dispatcher.load_base_prompt", return_value="BASE PROMPT"),
        patch("aia.core.dispatcher.list_available_skills", return_value=[]),
    ):
        result = AgentDispatcher._resolve(None)

    assert result.context_text.startswith("BASE PROMPT")
    assert "agent-specific context" in result.context_text


def test_resolve_prime_does_not_mutate_cached_config():
    """_resolve must return a copy of the prime config, not the live module cache."""
    prime_cfg = _fake_config()
    prime_cfg.context_text = "original"
    with (
        patch("aia.core.dispatcher.load_prime_config", return_value=prime_cfg),
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
        patch("aia.core.dispatcher.list_available_skills", return_value=[]),
    ):
        result1 = AgentDispatcher._resolve(None)
        result2 = AgentDispatcher._resolve(None)

    # Both calls should return independent objects
    assert result1 is not result2


# ---------------------------------------------------------------------------
# _resolve — named agent path
# ---------------------------------------------------------------------------


def test_resolve_named_agent_calls_load_named_agent():
    """When agent_name is provided, _resolve calls load_named_agent."""
    named_cfg = _fake_config("legal")
    with (
        patch("aia.core.dispatcher.load_named_agent", return_value=named_cfg) as mock_load,
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
        patch("aia.core.dispatcher.list_available_skills", return_value=[]),
    ):
        result = AgentDispatcher._resolve("legal")

    mock_load.assert_called_once_with("legal")
    assert result.name == "legal"


def test_resolve_named_agent_not_found_raises():
    """ValueError from load_named_agent propagates out of _resolve."""
    with (
        patch("aia.core.dispatcher.load_named_agent", side_effect=ValueError("No agent found")),
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
    ):
        with pytest.raises(ValueError, match="No agent found"):
            AgentDispatcher._resolve("nonexistent")


# ---------------------------------------------------------------------------
# _resolve — skill resolution
# ---------------------------------------------------------------------------


def test_resolve_loads_declared_skills():
    """Skills listed in agent config are loaded via load_named_skill."""
    cfg = _fake_config(skills=["pep8", "docstring"])
    skill1 = SkillConfig(slug="pep8", name="PEP 8")
    skill2 = SkillConfig(slug="docstring", name="Docstring")
    with (
        patch("aia.core.dispatcher.load_prime_config", return_value=cfg),
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
        patch("aia.core.dispatcher.load_named_skill", side_effect=[skill1, skill2]),
    ):
        result = AgentDispatcher._resolve(None)

    assert len(result.resolved_skills) == 2
    assert result.resolved_skills[0].slug == "pep8"
    assert result.resolved_skills[1].slug == "docstring"


def test_resolve_missing_skill_is_skipped_without_raising():
    """A skill slug that doesn't exist is silently skipped; others still load."""
    cfg = _fake_config(skills=["good", "missing"])
    good_skill = SkillConfig(slug="good", name="Good")
    with (
        patch("aia.core.dispatcher.load_prime_config", return_value=cfg),
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
        patch(
            "aia.core.dispatcher.load_named_skill",
            side_effect=[good_skill, ValueError("No skill found")],
        ),
    ):
        result = AgentDispatcher._resolve(None)

    assert len(result.resolved_skills) == 1
    assert result.resolved_skills[0].slug == "good"


def test_resolve_discover_skills_calls_list_available_skills():
    """When discover_skills=True, _resolve calls list_available_skills."""
    cfg = _fake_config(discover_skills=True)
    discovered = [SkillConfig(slug="auto", name="Auto")]
    with (
        patch("aia.core.dispatcher.load_prime_config", return_value=cfg),
        patch("aia.core.dispatcher.load_base_prompt", return_value="base"),
        patch("aia.core.dispatcher.list_available_skills", return_value=discovered) as mock_disc,
    ):
        result = AgentDispatcher._resolve(None)

    mock_disc.assert_called_once()
    assert result.resolved_skills == discovered

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import tempfile

import pytest

from aia.context.schema import AgentConfig, SkillConfig
from aia.context.loader import (
    parse_agent_md,
    parse_skill_md,
    load_named_agent,
    load_named_skill,
    load_project_agent_md,
)
from aia.core.security import SecurityManager, _ALWAYS_RESTRICTED


def test_agent_config_defaults():
    """Test default AgentConfig values."""
    config = AgentConfig()

    assert config.allowed_tools == []
    assert config.allow_subagents is False


def test_parse_agent_md_with_frontmatter():
    """Test parsing agent.md with YAML frontmatter."""
    content = """---
name: Legal
description: Reviews contracts
model: gpt-4o
allowed_tools:
  - read
  - write
  - move_to_trash
---

This is the context text.
"""

    config = parse_agent_md(content)

    assert config.name == "Legal"
    assert config.description == "Reviews contracts"
    assert config.model == "gpt-4o"
    assert "read" in config.allowed_tools
    assert "write" in config.allowed_tools
    assert "move_to_trash" in config.allowed_tools
    assert "context text" in config.context_text


def test_parse_agent_md_without_frontmatter():
    """Test that agent.md content without YAML frontmatter raises ValueError (no name)."""
    content = "Just plain context text here."

    with pytest.raises(ValueError, match="name"):
        parse_agent_md(content)


def test_is_tool_allowed():
    """Test tool permission checking."""
    config = AgentConfig(allowed_tools=["read", "write"])

    assert config.is_tool_allowed("read") is True
    assert config.is_tool_allowed("write") is True
    assert config.is_tool_allowed("move_to_trash") is False
    assert config.is_tool_allowed("invalid_tool") is False


def test_config_merge():
    """Test merging global and local configs."""
    global_config = AgentConfig(allowed_tools=["read"], context_text="Global context")

    local_config = AgentConfig(
        allowed_tools=["read", "move_to_trash"],
        context_text="Local context",
    )

    merged = global_config.merge_with(local_config)

    assert "move_to_trash" in merged.allowed_tools
    assert "read" in merged.allowed_tools
    assert "Global context" in merged.context_text
    assert "Local context" in merged.context_text


# ---------------------------------------------------------------------------
# Security boundary tests
# ---------------------------------------------------------------------------


def test_path_outside_directory_scope_is_blocked():
    """A path that escapes directory_scope is blocked by SecurityManager."""
    with tempfile.TemporaryDirectory() as tmpdir:
        config = AgentConfig()
        security = SecurityManager(config, directory_scope=tmpdir)
        security.allow_directory(tmpdir)

        outside_path = "/home/other_user/secret.txt"
        allowed, reason = security.check_file_access(outside_path, "read")
        assert allowed is False
        assert reason is not None


def test_always_restricted_floor_cannot_be_bypassed():
    """_ALWAYS_RESTRICTED paths are blocked regardless of AgentConfig."""
    with tempfile.TemporaryDirectory() as _:
        config = AgentConfig()
        security = SecurityManager(config, directory_scope="/")
        security.allow_directory("/")

        for base in _ALWAYS_RESTRICTED:
            test_path = str(base / "testfile")
            allowed, reason = security.check_file_access(test_path, "read")
            assert allowed is False, (
                f"Expected {test_path} to be blocked by _ALWAYS_RESTRICTED floor, "
                f"but it was allowed"
            )
            assert reason is not None


# ---------------------------------------------------------------------------
# parse_skill_md
# ---------------------------------------------------------------------------


def test_parse_skill_md_with_frontmatter():
    """Skill with valid frontmatter populates name and description."""
    content = """\
---
name: PEP 8 Reviewer
description: Reviews Python code for PEP 8 style compliance
---

Guidance text here.
"""
    skill = parse_skill_md(content)
    assert skill.name == "PEP 8 Reviewer"
    assert skill.description == "Reviews Python code for PEP 8 style compliance"


def test_parse_skill_md_without_frontmatter_returns_empty_skill():
    """Content without frontmatter produces a SkillConfig with no name/description."""
    skill = parse_skill_md("Just some guidance text.")
    assert skill.name is None
    assert skill.description is None


def test_parse_skill_md_returns_skill_config_instance():
    """Return type is always SkillConfig."""
    result = parse_skill_md("---\nname: Test\n---\nContent")
    assert isinstance(result, SkillConfig)


def test_parse_skill_md_invalid_yaml_frontmatter_returns_empty_skill():
    """Malformed YAML frontmatter produces an empty SkillConfig without raising."""
    content = "---\nkey: [unclosed bracket\n---\nContent"
    skill = parse_skill_md(content)
    assert skill.name is None


# ---------------------------------------------------------------------------
# load_project_agent_md
# ---------------------------------------------------------------------------


def test_load_project_agent_md_returns_text_when_present(tmp_path, monkeypatch):
    """AGENTS.md in cwd is read and its contents returned."""
    (tmp_path / "AGENTS.md").write_text("Project-level instructions.")
    monkeypatch.chdir(tmp_path)
    result = load_project_agent_md()
    assert result == "Project-level instructions."


def test_load_project_agent_md_returns_none_when_absent(tmp_path, monkeypatch):
    """None is returned when no AGENTS.md exists in cwd."""
    monkeypatch.chdir(tmp_path)
    assert load_project_agent_md() is None


def test_load_project_agent_md_returns_none_for_empty_file(tmp_path, monkeypatch):
    """None is returned when AGENTS.md is present but empty."""
    (tmp_path / "AGENTS.md").write_text("   ")
    monkeypatch.chdir(tmp_path)
    assert load_project_agent_md() is None


def test_load_project_agent_md_ignores_frontmatter_as_plain_text(tmp_path, monkeypatch):
    """AGENTS.md is treated as plain text — frontmatter is not parsed."""
    content = "---\nname: Ignored\n---\nActual instructions."
    (tmp_path / "AGENTS.md").write_text(content)
    monkeypatch.chdir(tmp_path)
    result = load_project_agent_md()
    assert result == content.strip()
    assert "Ignored" in result  # frontmatter present but not stripped


# ---------------------------------------------------------------------------
# load_named_agent
# ---------------------------------------------------------------------------


def test_load_named_agent_found_in_project_scope(tmp_path, monkeypatch):
    """Agent file at .aia/agents/<slug>.agent.md is discovered and parsed."""
    agents_dir = tmp_path / ".aia" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "legal.agent.md").write_text(
        "---\nname: Legal\ndescription: Reviews contracts\n---\nContext here.\n"
    )
    # Redirect cwd so relative path resolution finds the file
    monkeypatch.chdir(tmp_path)
    config = load_named_agent("legal")
    assert config.name == "Legal"
    assert config.description == "Reviews contracts"


def test_load_named_agent_not_found_raises(tmp_path, monkeypatch):
    """ValueError is raised when no matching agent file exists in either search path."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ValueError, match="No agent found"):
        load_named_agent("nonexistent-agent-xyz")


def test_load_named_agent_invalid_file_raises_not_not_found(tmp_path, monkeypatch):
    """A broken agent file surfaces a specific error, not a generic 'not found' message."""
    agents_dir = tmp_path / ".aia" / "agents"
    agents_dir.mkdir(parents=True)
    # Valid YAML but missing required 'name' field
    (agents_dir / "broken.agent.md").write_text("---\ndescription: No name here\n---\nContext.\n")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="found at"):
        load_named_agent("broken")


def test_load_named_agent_sets_source_file(tmp_path, monkeypatch):
    """source_file is populated with the path of the discovered agent file."""
    agents_dir = tmp_path / ".aia" / "agents"
    agents_dir.mkdir(parents=True)
    agent_file = agents_dir / "writer.agent.md"
    agent_file.write_text("---\nname: Writer\ndescription: Writes documents\n---\nContext.\n")
    monkeypatch.chdir(tmp_path)
    config = load_named_agent("writer")
    assert config.source_file is not None
    assert "writer.agent.md" in config.source_file


# ---------------------------------------------------------------------------
# load_named_skill
# ---------------------------------------------------------------------------


def test_load_named_skill_found_in_project_scope(tmp_path, monkeypatch):
    """Skill file at .aia/skills/<slug>/SKILL.md is discovered and parsed."""
    skill_dir = tmp_path / ".aia" / "skills" / "pep8"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: PEP 8 Reviewer\ndescription: PEP 8 style review\n---\nGuidance.\n"
    )
    monkeypatch.chdir(tmp_path)
    skill = load_named_skill("pep8")
    assert skill.slug == "pep8"
    assert skill.source_file is not None


def test_load_named_skill_not_found_raises(tmp_path, monkeypatch):
    """ValueError is raised when no SKILL.md exists for the requested slug."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ValueError, match="No skill found"):
        load_named_skill("nonexistent-skill-xyz")

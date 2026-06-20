# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import yaml
from pathlib import Path
from aia.context.schema import AgentConfig, SkillConfig
from aia.core.inference import ModelProfile, ThinkingEffort
from aia.log import get_logger

_log = get_logger("context.loader")


def parse_agent_md(content: str) -> AgentConfig:
    """
    Parse agent.md / *.agent.md content with YAML frontmatter.

    Format:
    ---
    name: Legal
    description: Reviews contracts and legal documents
    model: gpt-4o
    allowed_tools:
      - read
      - write
      - list_directory
      - move_to_trash
    allow_subagents: false
    skills:
      - pep8
      - docstring
    directory_scope: "./"
    ---
    Context text here...

    Args:
        content: Raw file content

    Returns:
        AgentConfig instance
    """
    config = AgentConfig()

    # Check for YAML frontmatter
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            frontmatter = parts[1].strip()
            context_text = parts[2].strip()

            # Parse YAML
            try:
                yaml_data = yaml.safe_load(frontmatter)
                if yaml_data:
                    # Parse identity
                    if "name" in yaml_data:
                        config.name = yaml_data["name"]
                    if "description" in yaml_data:
                        config.description = yaml_data["description"]
                    if "model" in yaml_data:
                        config.model = yaml_data["model"]

                    # Parse allowed_tools as plain slugs
                    if "allowed_tools" in yaml_data:
                        config.allowed_tools = [
                            str(t).lower() for t in yaml_data["allowed_tools"] if t
                        ]

                    # Permissions
                    if "allow_subagents" in yaml_data:
                        config.allow_subagents = bool(yaml_data["allow_subagents"])

                    # Skills manifest
                    if "skills" in yaml_data and isinstance(yaml_data["skills"], list):
                        config.skills = [str(s).lower() for s in yaml_data["skills"] if s]

                    # Skill discovery
                    if "discover_skills" in yaml_data:
                        config.discover_skills = bool(yaml_data["discover_skills"])

                    # Agent inference intent
                    if "model_profile" in yaml_data:
                        raw = str(yaml_data["model_profile"]).lower()
                        try:
                            config.model_profile = ModelProfile(raw)
                        except ValueError:
                            raise ValueError(
                                f"Invalid model_profile {raw!r} in agent frontmatter. "
                                f"Valid values: {[e.value for e in ModelProfile]}"
                            )

                    if "thinking_effort" in yaml_data:
                        raw = str(yaml_data["thinking_effort"]).lower()
                        try:
                            config.thinking_effort = ThinkingEffort(raw)
                        except ValueError:
                            raise ValueError(
                                f"Invalid thinking_effort {raw!r} in agent frontmatter. "
                                f"Valid values: {[e.value for e in ThinkingEffort]}"
                            )

                    # Directory scope
            except yaml.YAMLError:
                # Invalid YAML, treat entire content as context
                _log.warning(
                    "Invalid YAML frontmatter in agent.md — treating whole file as context"
                )
                context_text = content

            config.context_text = context_text
        else:
            # No proper frontmatter, use as context
            config.context_text = content
    else:
        # No frontmatter, use entire content as context
        config.context_text = content

    if not config.name:
        raise ValueError("Agent config is missing a required 'name' field in its YAML frontmatter.")
    if not config.description:
        raise ValueError(
            "Agent config is missing a required 'description' field in its YAML frontmatter."
        )

    return config


def load_named_agent(name: str) -> AgentConfig:
    """
    Load a named agent from the standard search paths.

    Resolution order:
    1. .aia/agents/<name>.agent.md  (project-scoped, highest priority)
    2. ~/.aia/agents/<name>.agent.md  (user-scoped, fallback)

    Args:
        name: Agent name (case-insensitive; matched by slug).

    Returns:
        AgentConfig parsed from the found file.

    Raises:
        ValueError: If no agent file is found under either path.
    """
    slug = name.lower()
    candidates = [
        Path(".aia") / "agents" / f"{slug}.agent.md",
        Path.home() / ".aia" / "agents" / f"{slug}.agent.md",
    ]
    for path in candidates:
        if path.exists():
            try:
                config = parse_agent_md(path.read_text())
                config.source_file = str(path)
                _log.debug("loaded named agent '%s' from %s", name, path)
                return config
            except Exception as exc:
                raise ValueError(
                    f"Agent file found at '{path}' but could not be loaded: {exc}"
                ) from exc
    raise ValueError(
        f"No agent found for '{name}'. Searched:\n" + "\n".join(f"  {p}" for p in candidates)
    )


def parse_skill_md(content: str) -> SkillConfig:
    """
    Parse a SKILL.md file with optional YAML frontmatter.

    Format:
    ---
    name: PEP 8 Reviewer
    description: Reviews Python code for PEP 8 style compliance
    ---
    Guidance text here...

    Args:
        content: Raw SKILL.md file content.

    Returns:
        SkillConfig with metadata and context_text populated.
    """
    from aia.context.schema import SkillConfig as _SC  # local to avoid re-export confusion

    skill = _SC()

    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            frontmatter = parts[1].strip()
            context_text = parts[2].strip()
            try:
                yaml_data = yaml.safe_load(frontmatter)
                if yaml_data:
                    if "name" in yaml_data:
                        skill.name = yaml_data["name"]
                    if "description" in yaml_data:
                        skill.description = yaml_data["description"]
            except yaml.YAMLError:
                _log.warning(
                    "Invalid YAML frontmatter in SKILL.md — treating whole file as context"
                )
                context_text = content
            # SkillConfig doesn't carry context_text in the manifest;
            # it's read lazily by the use_skill tool from source_file.
            _ = context_text  # parsed but not stored here
        # else: malformed frontmatter — leave skill empty
    # No frontmatter is valid for skills (pure context files)

    return skill


def load_project_agent_md() -> str | None:
    """
    Load the project-level AGENTS.md from the current working directory.

    AGENTS.md is treated as plain Markdown — no frontmatter parsing.
    Its contents are appended to every agent's context at runtime.

    Returns:
        The file contents as a string, or None if the file does not exist.
    """
    path = Path.cwd() / "AGENTS.md"
    if not path.exists():
        _log.debug("no AGENTS.md found in cwd (%s)", Path.cwd())
        return None
    text = path.read_text(encoding="utf-8").strip()
    _log.debug("loaded project AGENTS.md from %s", path)
    return text or None


def list_available_agents() -> list[tuple[str, "AgentConfig"]]:
    """
    Return all discoverable agents as (slug, AgentConfig) tuples.

    Scans:
    1. .aia/agents/*.agent.md  (project-scoped)
    2. ~/.aia/agents/*.agent.md  (user-scoped)

    A synthetic "prime" entry representing the built-in default agent is
    always prepended.

    Returns:
        List of (slug, AgentConfig) — slug is the bare filename stem
        (e.g. "legal" for "legal.agent.md").  Duplicate slugs from the
        user scope are omitted when a project-scoped file already exists.
    """
    from aia.context.prompts import load_prime_config

    results: list[tuple[str, AgentConfig]] = []
    seen: set[str] = set()

    # Built-in prime agent
    try:
        prime = load_prime_config()
        prime_slug = "prime"
        results.append((prime_slug, prime))
        seen.add(prime_slug)
    except Exception:
        _log.warning("Could not load prime agent config")

    search_dirs = [
        Path(".aia") / "agents",
        Path.home() / ".aia" / "agents",
    ]
    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        for agent_file in sorted(search_dir.glob("*.agent.md")):
            stem = agent_file.stem  # e.g. "legal.agent"
            slug = stem.replace(".agent", "").lower()
            if slug in seen:
                continue
            try:
                config = parse_agent_md(agent_file.read_text())
                config.source_file = str(agent_file)
                results.append((slug, config))
                seen.add(slug)
            except Exception:
                _log.warning("Could not load agent file %s", agent_file, exc_info=True)

    return results


def list_available_skills() -> list[SkillConfig]:
    """
    Return all discoverable skills as SkillConfig instances, sorted alphabetically by slug.

    Scans:
    1. .aia/skills/<slug>/SKILL.md  (project-scoped)
    2. ~/.aia/skills/<slug>/SKILL.md  (user-scoped)

    Duplicate slugs from the user scope are omitted when a project-scoped
    file already exists.
    """
    results: list[SkillConfig] = []
    seen: set[str] = set()

    search_dirs = [
        Path(".aia/skills"),
        Path.home() / ".aia" / "skills",
    ]
    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
        for skill_file in sorted(search_dir.glob("*/SKILL.md")):
            slug = skill_file.parent.name.lower()
            if slug in seen:
                continue
            try:
                skill = parse_skill_md(skill_file.read_text())
                skill.slug = slug
                skill.source_file = str(skill_file)
                results.append(skill)
                seen.add(slug)
            except Exception:
                _log.warning("Could not load skill '%s' from %s", slug, skill_file, exc_info=True)

    return sorted(results, key=lambda s: s.slug or "")


def load_named_skill(slug: str) -> SkillConfig:
    """
    Load skill metadata from the standard search paths.

    Resolution order:
    1. .aia/skills/<slug>/SKILL.md  (project-scoped, highest priority)
    2. ~/.aia/skills/<slug>/SKILL.md  (user-scoped, fallback)

    Only metadata (name, description, source_file) is loaded here.
    The full context_text is read lazily by the use_skill tool.

    Args:
        slug: Skill slug (lowercase folder name).

    Returns:
        SkillConfig with slug, name, description, and source_file set.

    Raises:
        ValueError: If no SKILL.md is found under either path.
    """
    slug = slug.lower()
    candidates = [
        Path(".aia/skills") / slug / "SKILL.md",
        Path.home() / ".aia" / "skills" / slug / "SKILL.md",
    ]
    for path in candidates:
        if path.exists():
            try:
                skill = parse_skill_md(path.read_text())
                skill.slug = slug
                skill.source_file = str(path)
                _log.debug("loaded skill '%s' from %s", slug, path)
                return skill
            except Exception:
                _log.warning("Failed to load skill '%s' from %s", slug, path, exc_info=True)
    raise ValueError(
        f"No skill found for '{slug}'. Searched:\n" + "\n".join(f"  {p}" for p in candidates)
    )

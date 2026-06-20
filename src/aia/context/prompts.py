# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Load bundled prompt data from package resources."""

from importlib.resources import files

from aia.log import get_logger

_log = get_logger("context.prompts")

_base_prompt: str | None = None
_prime_config = None


def load_base_prompt() -> str:
    """Return the bundled base prompt text (cached after first load)."""
    global _base_prompt
    if _base_prompt is None:
        _base_prompt = files("aia").joinpath("data/base_prompt.md").read_text(encoding="utf-8")
        _log.debug("loaded base prompt from package data")
    return _base_prompt


def load_prime_config():
    """Return the full AgentConfig parsed from the bundled prime agent (cached after first load)."""
    global _prime_config
    if _prime_config is None:
        from aia.context.loader import parse_agent_md
        from aia.context.schema import AgentConfig  # noqa: F401

        raw = files("aia").joinpath("data/prime.agent.md").read_text(encoding="utf-8")
        _prime_config = parse_agent_md(raw)
        _log.debug("loaded prime config from package data")
    return _prime_config

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from typing import Mapping

from aia.core.inference import ReasoningLevel

# Anthropic extended thinking: ReasoningLevel → budget_tokens
ANTHROPIC_REASONING_BUDGET: Mapping[ReasoningLevel, int] = {
    ReasoningLevel.LOW: 1024,
    ReasoningLevel.MEDIUM: 4096,
    ReasoningLevel.HIGH: 10000,
    ReasoningLevel.XHIGH: 20000,
}

# OpenAI Responses API: ReasoningLevel → reasoning dict (exposes reasoning tokens)
OPENAI_RESPONSES_REASONING: Mapping[ReasoningLevel, dict] = {
    ReasoningLevel.LOW: {"effort": "low"},
    ReasoningLevel.MEDIUM: {"effort": "medium"},
    ReasoningLevel.HIGH: {"effort": "high"},
    ReasoningLevel.XHIGH: {"effort": "high"},  # OpenAI ceiling is "high"
}

# Ollama reasoning models: ReasoningLevel → reasoning string (or True for default)
OLLAMA_REASONING_EFFORT: Mapping[ReasoningLevel, str] = {
    ReasoningLevel.LOW: "low",
    ReasoningLevel.MEDIUM: "medium",
    ReasoningLevel.HIGH: "high",
    ReasoningLevel.XHIGH: "high",  # Ollama ceiling is "high"
}

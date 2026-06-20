# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import pytest


@pytest.fixture(autouse=True)
def clear_api_keys(monkeypatch):
    """Ensure no real API keys leak into unit tests."""
    for key in [
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENROUTER_API_KEY",
        "OLLAMA_BASE_URL",
    ]:
        monkeypatch.delenv(key, raising=False)

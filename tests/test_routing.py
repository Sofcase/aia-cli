# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for ModelRouter — model creation, caching, and fallback logic."""

import pytest
from unittest.mock import MagicMock, patch

from aia.core.models import ModelInfo, Service
from aia.core.routing import ModelRouter


def _model_info(model_id="gemini-1.5-flash", service=Service.GOOGLE):
    return ModelInfo(id=model_id, name=model_id, service=service, description="test")


# ---------------------------------------------------------------------------
# Constructor / fallback logic
# ---------------------------------------------------------------------------


def test_explicit_default_model_id_is_used():
    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(google_api_key="key", default_model_id="gpt-4-turbo")
    assert router.current_model_id == "gpt-4-turbo"


def test_config_default_model_is_preferred():
    with patch("aia.core.routing.get_default_model", return_value="gemini-1.5-pro"):
        router = ModelRouter()
    assert router.current_model_id == "gemini-1.5-pro"


def test_fallback_selects_google_when_key_present():
    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(google_api_key="fake-key")
    assert router.current_model_id == "gemini-1.5-flash"


def test_fallback_selects_openai_when_only_openai_key():
    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(openai_api_key="fake-key", ollama_base_url="")
    assert router.current_model_id == "gpt-4-turbo"


def test_fallback_selects_anthropic_when_only_anthropic_key():
    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(anthropic_api_key="fake-key", ollama_base_url="")
    assert router.current_model_id == "claude-3-opus-20240229"


def test_fallback_selects_openrouter_when_only_openrouter_key():
    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(openrouter_api_key="fake-key", ollama_base_url="")
    assert router.current_model_id == "openai/gpt-4-turbo"


def test_fallback_selects_ollama_when_only_ollama_url():
    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(ollama_base_url="http://localhost:11434")
    assert router.current_model_id == "llama3"


def test_fallback_raises_with_no_keys_and_no_config_default():
    with patch("aia.core.routing.get_default_model", return_value=None):
        with pytest.raises(ValueError, match="No API keys"):
            ModelRouter(ollama_base_url="")


# ---------------------------------------------------------------------------
# get_model_by_id / caching
# ---------------------------------------------------------------------------


def test_get_model_by_id_creates_and_caches():
    info = _model_info()
    fake_llm = MagicMock()
    with (
        patch("aia.core.routing.get_default_model", return_value="gemini-1.5-flash"),
        patch("aia.core.routing.get_model_by_id", return_value=info),
        patch("langchain_google_genai.ChatGoogleGenerativeAI", return_value=fake_llm),
    ):
        router = ModelRouter(google_api_key="key")
        result1 = router.get_model_by_id("gemini-1.5-flash")
        result2 = router.get_model_by_id("gemini-1.5-flash")

    assert result1 is fake_llm
    assert result2 is fake_llm
    # Cache key is (model_id, InferenceConfig)
    assert any(k[0] == "gemini-1.5-flash" for k in router._model_cache)


def test_unknown_model_id_raises():
    with (
        patch("aia.core.routing.get_default_model", return_value="gemini-1.5-flash"),
        patch("aia.core.routing.get_model_by_id", return_value=None),
    ):
        router = ModelRouter(google_api_key="key")
        with pytest.raises(ValueError, match="Unknown model"):
            router.get_model_by_id("nonexistent-model")


def test_get_current_model_returns_llm_for_current_id():
    info = _model_info()
    fake_llm = MagicMock()
    with (
        patch("aia.core.routing.get_default_model", return_value="gemini-1.5-flash"),
        patch("aia.core.routing.get_model_by_id", return_value=info),
        patch("langchain_google_genai.ChatGoogleGenerativeAI", return_value=fake_llm),
    ):
        router = ModelRouter(google_api_key="key")
        result = router.get_current_model()

    assert result is fake_llm


# ---------------------------------------------------------------------------
# _create_model — missing API key guards
# ---------------------------------------------------------------------------


def test_create_google_model_raises_without_key():
    info = _model_info(service=Service.GOOGLE)
    from aia.core.inference import InferenceConfig

    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(openai_api_key="key", ollama_base_url="")
        with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
            router._create_model(info, InferenceConfig())


def test_create_openai_model_raises_without_key():
    info = _model_info("gpt-4-turbo", Service.OPENAI)
    from aia.core.inference import InferenceConfig

    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(google_api_key="key")
        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            router._create_model(info, InferenceConfig())


def test_create_anthropic_model_raises_without_key():
    info = _model_info("claude-3-opus-20240229", Service.ANTHROPIC)
    from aia.core.inference import InferenceConfig

    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(google_api_key="key")
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            router._create_model(info, InferenceConfig())


def test_create_openrouter_model_raises_without_key():
    info = _model_info("openai/gpt-4-turbo", Service.OPENROUTER)
    from aia.core.inference import InferenceConfig

    with patch("aia.core.routing.get_default_model", return_value=None):
        router = ModelRouter(google_api_key="key")
        with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
            router._create_model(info, InferenceConfig())


def test_create_ollama_model_does_not_require_key():
    info = _model_info("llama3", Service.OLLAMA)
    fake_llm = MagicMock()
    from aia.core.inference import InferenceConfig

    with (
        patch("aia.core.routing.get_default_model", return_value=None),
        patch("langchain_ollama.ChatOllama", return_value=fake_llm),
    ):
        router = ModelRouter(ollama_base_url="http://localhost:11434")
        result = router._create_model(info, InferenceConfig())

    assert result is fake_llm


# ---------------------------------------------------------------------------
# set_current_model
# ---------------------------------------------------------------------------


def test_set_current_model_returns_true_on_success():
    info = _model_info()
    fake_llm = MagicMock()
    with (
        patch("aia.core.routing.get_default_model", return_value="gemini-1.5-flash"),
        patch("aia.core.routing.get_model_by_id", return_value=info),
        patch("langchain_google_genai.ChatGoogleGenerativeAI", return_value=fake_llm),
    ):
        router = ModelRouter(google_api_key="key")
        result = router.set_current_model("gemini-1.5-flash")

    assert result is True
    assert router.current_model_id == "gemini-1.5-flash"


def test_set_current_model_returns_false_on_unknown_id():
    with (
        patch("aia.core.routing.get_default_model", return_value="gemini-1.5-flash"),
        patch("aia.core.routing.get_model_by_id", return_value=None),
    ):
        router = ModelRouter(google_api_key="key")
        result = router.set_current_model("not-a-real-model")

    assert result is False

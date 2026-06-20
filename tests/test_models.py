# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for models.py — _load_models_from_config, get_model_by_id, get_available_models."""

from unittest.mock import patch

from aia.config.defaults import ProviderCredentials
from aia.core.models import (
    ModelInfo,
    Service,
    _load_models_from_config,
    get_available_models,
    get_available_services,
    get_model_by_id,
    get_models_by_service,
)

SAMPLE_CONFIG = {
    "models": {
        "default": {"provider": "google", "name": "gemini-1.5-flash"},
        "google": [
            {"name": "gemini-1.5-flash", "description": "Fast"},
            {"name": "gemini-1.5-pro", "description": "Advanced"},
        ],
        "openai": [
            {"name": "gpt-4-turbo", "description": "Latest"},
        ],
        "anthropic": [
            {"name": "claude-3-opus-20240229", "description": "Best"},
        ],
        "openrouter": [
            {"name": "openai/gpt-4-turbo", "description": "Via gateway"},
        ],
        "ollama": [
            {"name": "llama3", "description": "Local"},
        ],
    }
}


# ---------------------------------------------------------------------------
# _load_models_from_config
# ---------------------------------------------------------------------------


def test_load_models_from_config_parses_all_services():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = _load_models_from_config()

    assert len(models) == 6
    service_names = {m.service for m in models}
    assert Service.GOOGLE in service_names
    assert Service.OPENAI in service_names
    assert Service.ANTHROPIC in service_names
    assert Service.OPENROUTER in service_names
    assert Service.OLLAMA in service_names


def test_load_models_from_config_skips_default_key():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = _load_models_from_config()

    ids = [m.id for m in models]
    assert "default" not in ids


def test_load_models_from_config_skips_unknown_service():
    config = {
        "models": {
            "google": [{"name": "gemini-1.5-flash", "description": ""}],
            "not-a-service": [{"name": "mystery-model", "description": ""}],
        }
    }
    with patch("aia.core.models.load_config", return_value=config):
        models = _load_models_from_config()

    ids = [m.id for m in models]
    assert "mystery-model" not in ids
    assert "gemini-1.5-flash" in ids


def test_load_models_from_config_empty_config():
    with patch("aia.core.models.load_config", return_value={}):
        models = _load_models_from_config()
    assert models == []


def test_load_models_returns_model_info_instances():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = _load_models_from_config()
    assert all(isinstance(m, ModelInfo) for m in models)


# ---------------------------------------------------------------------------
# get_model_by_id
# ---------------------------------------------------------------------------


def test_get_model_by_id_found():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        model = get_model_by_id("gemini-1.5-flash")

    assert model is not None
    assert model.id == "gemini-1.5-flash"
    assert model.service == Service.GOOGLE


def test_get_model_by_id_not_found_returns_none():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        model = get_model_by_id("nonexistent-model-xyz")

    assert model is None


def test_get_model_by_id_openai_model():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        model = get_model_by_id("gpt-4-turbo")

    assert model is not None
    assert model.service == Service.OPENAI


# ---------------------------------------------------------------------------
# get_available_services
# ---------------------------------------------------------------------------


def test_get_available_services_with_all_keys():
    creds = ProviderCredentials(
        google_key="g",
        openai_key="o",
        anthropic_key="a",
        openrouter_key="r",
        ollama_url="http://localhost:11434",
    )
    services = get_available_services(creds)
    assert Service.GOOGLE in services
    assert Service.OPENAI in services
    assert Service.ANTHROPIC in services
    assert Service.OPENROUTER in services
    assert Service.OLLAMA in services


def test_get_available_services_empty_when_no_keys():
    services = get_available_services(ProviderCredentials())
    assert services == []


def test_get_available_services_google_only():
    services = get_available_services(ProviderCredentials(google_key="key"))
    assert services == [Service.GOOGLE]


# ---------------------------------------------------------------------------
# get_available_models
# ---------------------------------------------------------------------------


def test_get_available_models_filters_by_available_service():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = get_available_models(ProviderCredentials(google_key="fake-key"))

    service_set = {m.service for m in models}
    assert service_set == {Service.GOOGLE}
    assert len(models) == 2  # gemini-1.5-flash + gemini-1.5-pro


def test_get_available_models_empty_when_no_keys():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = get_available_models(ProviderCredentials())
    assert models == []


def test_get_available_models_multiple_services():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = get_available_models(ProviderCredentials(google_key="g", openai_key="o"))

    service_set = {m.service for m in models}
    assert Service.GOOGLE in service_set
    assert Service.OPENAI in service_set
    assert Service.ANTHROPIC not in service_set


# ---------------------------------------------------------------------------
# get_models_by_service
# ---------------------------------------------------------------------------


def test_get_models_by_service_returns_correct_service():
    with patch("aia.core.models.load_config", return_value=SAMPLE_CONFIG):
        models = get_models_by_service(Service.OPENAI)

    assert len(models) == 1
    assert models[0].id == "gpt-4-turbo"
    assert all(m.service == Service.OPENAI for m in models)


def test_get_models_by_service_empty_when_no_match():
    config = {"models": {"google": [{"name": "gemini-1.5-flash", "description": ""}]}}
    with patch("aia.core.models.load_config", return_value=config):
        models = get_models_by_service(Service.OPENAI)
    assert models == []

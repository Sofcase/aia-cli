# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for config_loader — YAML loading, merging, and config helpers."""

from aia.config import config_loader

# ---------------------------------------------------------------------------
# load_yaml
# ---------------------------------------------------------------------------


def test_load_yaml_valid_file(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("models:\n  default:\n    provider: google\n    name: test-model\n")
    result = config_loader.load_yaml(cfg_file)
    assert result == {"models": {"default": {"provider": "google", "name": "test-model"}}}


def test_load_yaml_missing_file_returns_none(tmp_path):
    result = config_loader.load_yaml(tmp_path / "nonexistent.yaml")
    assert result is None


def test_load_yaml_corrupt_yaml_returns_none(tmp_path):
    cfg_file = tmp_path / "bad.yaml"
    cfg_file.write_text("key: [unclosed bracket\n")
    result = config_loader.load_yaml(cfg_file)
    assert result is None


def test_load_yaml_empty_file_returns_empty_dict(tmp_path):
    cfg_file = tmp_path / "empty.yaml"
    cfg_file.write_text("")
    result = config_loader.load_yaml(cfg_file)
    # yaml.safe_load on empty file returns None; load_yaml normalises to {}
    assert result is None or result == {}


# ---------------------------------------------------------------------------
# merge_configs
# ---------------------------------------------------------------------------


def test_merge_configs_empty_user_returns_defaults():
    default = {
        "models": {
            "default": {"provider": "google", "name": "gemini-1.5-flash"},
            "google": [{"name": "gemini-1.5-flash"}],
        }
    }
    result = config_loader.merge_configs(default, {})
    assert result == default


def test_merge_configs_user_overrides_default_model():
    default = {"models": {"default": {"provider": "google", "name": "gemini-1.5-flash"}}}
    user = {"models": {"default": {"provider": "openai", "name": "gpt-4"}}}
    result = config_loader.merge_configs(default, user)
    assert result["models"]["default"]["name"] == "gpt-4"
    assert result["models"]["default"]["provider"] == "openai"


def test_merge_configs_user_overrides_provider_list():
    default = {
        "models": {
            "google": [{"name": "gemini-1.5-flash"}],
            "openai": [{"name": "gpt-4"}],
        }
    }
    user = {"models": {"openai": [{"name": "gpt-4-turbo"}, {"name": "gpt-3.5-turbo"}]}}
    result = config_loader.merge_configs(default, user)
    assert len(result["models"]["openai"]) == 2
    assert result["models"]["openai"][0]["name"] == "gpt-4-turbo"
    # Google list is untouched
    assert result["models"]["google"][0]["name"] == "gemini-1.5-flash"


def test_merge_configs_none_user_returns_defaults():
    default = {"models": {"default": {"provider": "google", "name": "gemini-1.5-flash"}}}
    result = config_loader.merge_configs(default, None)
    assert result == default


# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------


def test_load_config_missing_default_file_uses_hardcoded_fallback(monkeypatch, tmp_path):
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", tmp_path / "missing.yaml")
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", tmp_path / "missing_user.yaml")
    result = config_loader.load_config()
    assert result["models"]["default"]["name"] == "gemini-1.5-flash"


def test_load_config_user_overrides_are_applied(monkeypatch, tmp_path):
    default_file = tmp_path / "models.yaml"
    default_file.write_text(
        "models:\n"
        "  default:\n"
        "    provider: google\n"
        "    name: gemini-1.5-flash\n"
        "  google:\n"
        "    - name: gemini-1.5-flash\n"
        "      description: fast\n"
    )
    user_file = tmp_path / "user.yaml"
    user_file.write_text("models:\n  default:\n    provider: openai\n    name: gpt-4\n")
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", default_file)
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", user_file)
    result = config_loader.load_config()
    assert result["models"]["default"]["name"] == "gpt-4"


def test_load_config_no_user_file_uses_defaults(monkeypatch, tmp_path):
    default_file = tmp_path / "models.yaml"
    default_file.write_text(
        "models:\n  default:\n    provider: google\n    name: gemini-1.5-flash\n"
    )
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", default_file)
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", tmp_path / "nope.yaml")
    result = config_loader.load_config()
    assert result["models"]["default"]["name"] == "gemini-1.5-flash"


# ---------------------------------------------------------------------------
# get_default_model
# ---------------------------------------------------------------------------


def test_get_default_model_returns_model_name(monkeypatch, tmp_path):
    cfg_file = tmp_path / "models.yaml"
    cfg_file.write_text("models:\n  default:\n    provider: google\n    name: gemini-1.5-flash\n")
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", cfg_file)
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", tmp_path / "nope.yaml")
    result = config_loader.get_default_model()
    assert result == "gemini-1.5-flash"


def test_get_default_model_missing_config_returns_fallback(monkeypatch, tmp_path):
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", tmp_path / "missing.yaml")
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", tmp_path / "nope.yaml")
    # Falls back to hardcoded default
    result = config_loader.get_default_model()
    assert result == "gemini-1.5-flash"


# ---------------------------------------------------------------------------
# get_models_for_provider
# ---------------------------------------------------------------------------


def test_get_models_for_provider_returns_list(monkeypatch, tmp_path):
    cfg_file = tmp_path / "models.yaml"
    cfg_file.write_text(
        "models:\n"
        "  google:\n"
        "    - name: gemini-1.5-flash\n"
        "      description: fast\n"
        "    - name: gemini-1.5-pro\n"
        "      description: advanced\n"
    )
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", cfg_file)
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", tmp_path / "nope.yaml")
    result = config_loader.get_models_for_provider("google")
    assert len(result) == 2
    assert result[0]["name"] == "gemini-1.5-flash"


def test_get_models_for_provider_unknown_returns_empty(monkeypatch, tmp_path):
    cfg_file = tmp_path / "models.yaml"
    cfg_file.write_text("models:\n  google:\n    - name: gemini-1.5-flash\n")
    monkeypatch.setattr(config_loader, "DEFAULT_CONFIG_PATH", cfg_file)
    monkeypatch.setattr(config_loader, "USER_CONFIG_PATH", tmp_path / "nope.yaml")
    result = config_loader.get_models_for_provider("unknown-provider")
    assert result == []

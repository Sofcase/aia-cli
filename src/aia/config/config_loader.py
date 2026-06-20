# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Configuration loader for AIA CLI."""

from pathlib import Path
import yaml
from typing import Dict, Any, Optional
from aia.log import get_logger

_log = get_logger("config.loader")

# Paths
DEFAULT_CONFIG_PATH = Path(__file__).parent / "models.yaml"
USER_CONFIG_PATH = Path.home() / ".aia" / "config.yaml"


def load_yaml(path: Path) -> Optional[Dict[str, Any]]:
    """Load YAML file safely."""
    try:
        if path.exists():
            with open(path, "r") as f:
                return yaml.safe_load(f) or {}
    except Exception:
        _log.warning("Failed to load config file %s", path, exc_info=True)
    return None


def merge_configs(default: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge user config into default config.

    User config overrides default config at the provider level.
    If user specifies models for a provider, the entire provider list is replaced.
    """
    merged = default.copy()

    if not user:
        return merged

    # Merge models section
    if "models" in user and "models" in merged:
        # Override default model if user specifies one
        if "default" in user["models"]:
            merged["models"]["default"] = user["models"]["default"]

        # Override provider model lists
        for provider in ["google", "openai", "anthropic", "openrouter", "ollama"]:
            if provider in user["models"]:
                merged["models"][provider] = user["models"][provider]

    # Merge logging section — user values replace defaults key-by-key
    if "logging" in user:
        merged["logging"] = {**merged.get("logging", {}), **user["logging"]}

    return merged


def get_log_config() -> Dict[str, Any]:
    """Return the merged logging sub-config dict (keys: level, file, format)."""
    return load_config().get("logging", {})


def load_config() -> Dict[str, Any]:
    """
    Load and merge configuration.

    Returns merged config with user overrides applied to defaults.
    """
    # Load default config (ships with app)
    default_config = load_yaml(DEFAULT_CONFIG_PATH)
    if not default_config:
        # Fallback if default config is missing
        default_config = {"models": {"default": {"provider": "google", "name": "gemini-1.5-flash"}}}

    # Load user config (optional)
    user_config = load_yaml(USER_CONFIG_PATH)

    # Merge and return
    return merge_configs(default_config, user_config or {})


def get_default_model() -> Optional[str]:
    """
    Get default model name from config.

    Returns:
        Model name string, e.g. "gemini-1.5-flash", or None
    """
    config = load_config()
    default = config.get("models", {}).get("default", {})
    return default.get("name")  # e.g. "gemini-1.5-flash" or None


def get_models_for_provider(provider: str) -> list[Dict[str, str]]:
    """
    Get configured models for a provider.

    Args:
        provider: Provider name (google, openai, anthropic, etc)

    Returns:
        List of model configs with 'name' and optional 'description'
    """
    config = load_config()
    models = config.get("models", {}).get(provider, [])
    return models if models else []


def _extract_inference_config_from_entry(entry: Dict[str, Any]):
    """Parse inference knobs from a YAML model entry into an InferenceConfig."""
    # Import here to avoid circular imports at module load time
    from aia.core.inference import InferenceConfig, ReasoningLevel

    raw_reasoning = entry.get("reasoning_level")
    reasoning_level = None
    if raw_reasoning is not None:
        try:
            reasoning_level = ReasoningLevel(str(raw_reasoning).lower())
        except ValueError:
            _log.warning(
                "Unknown reasoning_level value %r in model config — ignoring", raw_reasoning
            )

    raw_temp = entry.get("temperature")
    temperature = float(raw_temp) if raw_temp is not None else None

    raw_max = entry.get("max_tokens")
    max_tokens = int(raw_max) if raw_max is not None else None

    raw_top_p = entry.get("top_p")
    top_p = float(raw_top_p) if raw_top_p is not None else None

    return InferenceConfig(
        temperature=temperature,
        max_tokens=max_tokens,
        reasoning_level=reasoning_level,
        top_p=top_p,
    )


def _find_model_entry(config: Dict[str, Any], model_name: str) -> Optional[Dict[str, Any]]:
    """Find a model entry by name across all provider lists in a config dict."""
    models_block = config.get("models", {})
    for key, entries in models_block.items():
        if key == "default" or not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict) and entry.get("name") == model_name:
                return entry
    return None


def get_shipped_inference_config(model_name: str):
    """Return the InferenceConfig from models.yaml for the given model name."""
    from aia.core.inference import InferenceConfig

    raw = load_yaml(DEFAULT_CONFIG_PATH) or {}
    entry = _find_model_entry(raw, model_name)
    if entry is None:
        return InferenceConfig()
    return _extract_inference_config_from_entry(entry)


def get_user_inference_config(model_name: str):
    """Return the InferenceConfig from aia-config.yaml for the given model name."""
    from aia.core.inference import InferenceConfig

    raw = load_yaml(USER_CONFIG_PATH) or {}
    entry = _find_model_entry(raw, model_name)
    if entry is None:
        return InferenceConfig()
    return _extract_inference_config_from_entry(entry)

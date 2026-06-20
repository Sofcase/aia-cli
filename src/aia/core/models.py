# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from dataclasses import dataclass
from typing import List, Optional
from enum import Enum

from aia.config.config_loader import load_config
from aia.config.defaults import ProviderCredentials


class Service(str, Enum):
    """LLM service providers."""

    GOOGLE = "google"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"


class Provider(str, Enum):
    """Model providers/creators."""

    GOOGLE = "Google"
    OPENAI = "OpenAI"
    ANTHROPIC = "Anthropic"
    META = "Meta"
    MISTRAL = "Mistral"
    COHERE = "Cohere"


@dataclass
class ModelInfo:
    """Model information."""

    id: str
    name: str
    service: Service
    description: str
    context_window: int = 128000

    @property
    def display_name(self) -> str:
        """Display name for UI."""
        return self.name


def _has_api_key(service: Service, creds: ProviderCredentials) -> bool:
    """Check if the API key for a service is configured."""
    if service == Service.GOOGLE:
        return bool(creds.google_key)
    elif service == Service.OPENAI:
        return bool(creds.openai_key)
    elif service == Service.ANTHROPIC:
        return bool(creds.anthropic_key)
    elif service == Service.OPENROUTER:
        return bool(creds.openrouter_key)
    elif service == Service.OLLAMA:
        return bool(creds.ollama_url)
    return False


def get_model_by_id(model_id: str) -> Optional[ModelInfo]:
    """Get model info by ID."""
    # Load models from config
    models = _load_models_from_config()

    for model in models:
        if model.id == model_id:
            return model
    return None


def _load_models_from_config() -> List[ModelInfo]:
    """Load models from configuration file."""
    models = []
    config = load_config()

    if "models" not in config:
        return models

    models_config = config["models"]

    # Iterate through each service in config (skip 'default' key)
    for service_name, service_models in models_config.items():
        if service_name == "default":
            continue

        # Check if this is a valid service
        try:
            service = Service(service_name)
        except ValueError:
            continue

        # Add models for this service
        for model_config in service_models:
            model_name = model_config.get("name")
            model_desc = model_config.get("description", "")

            if model_name:
                models.append(
                    ModelInfo(
                        id=model_name if service == Service.OLLAMA else model_name,
                        name=model_name,
                        service=service,
                        description=model_desc,
                        context_window=128000,  # Default, could be added to config
                    )
                )

    return models


def get_models_by_service(service: Service) -> List[ModelInfo]:
    """Get all models for a service."""
    models = _load_models_from_config()
    return [m for m in models if m.service == service]


@dataclass
class ExecutionStep:
    """A single step in the execution history."""

    step_number: int
    action: str
    tool: str
    input_params: dict
    output: Optional[str] = None
    success: bool = True
    error: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "ExecutionStep":
        """Reconstruct an ExecutionStep from a plain dict (e.g. after LangGraph deserialization)."""
        return cls(
            step_number=data.get("step_number", 0),
            action=data.get("action", ""),
            tool=data.get("tool", ""),
            input_params=data.get("input_params") or {},
            output=data.get("output"),
            success=data.get("success", True),
            error=data.get("error"),
        )

    def describe(self) -> str:
        """Return a human-friendly description of this step."""
        from aia.core.tools import TOOL_REGISTRY

        tool_def = TOOL_REGISTRY.get(self.tool)
        if tool_def:
            return tool_def.describe(self.input_params or {})
        return self.tool.replace("_tool", "").replace("_", " ").title()


def get_available_services(creds: Optional[ProviderCredentials] = None) -> List[Service]:
    """Get list of available services based on configured credentials."""
    if creds is None:
        creds = ProviderCredentials()
    available = []

    if creds.google_key:
        available.append(Service.GOOGLE)
    if creds.openai_key:
        available.append(Service.OPENAI)
    if creds.anthropic_key:
        available.append(Service.ANTHROPIC)
    if creds.openrouter_key:
        available.append(Service.OPENROUTER)
    if creds.ollama_url:
        available.append(Service.OLLAMA)

    return available


def get_available_models(creds: Optional[ProviderCredentials] = None) -> List[ModelInfo]:
    """Get all available models based on configured credentials."""
    services = get_available_services(creds)

    models = _load_models_from_config()
    available = []

    for model in models:
        if model.service in services:
            available.append(model)

    return available


def get_default_model(creds: ProviderCredentials) -> Optional[str]:
    """Get the default model ID from config or based on available API keys."""
    config = load_config()

    # Try to get default from config
    if "models" in config and "default" in config["models"]:
        default_config = config["models"]["default"]
        provider = default_config.get("provider")
        name = default_config.get("name")

        if provider and name:
            # Check if the provider has an API key
            try:
                service = Service(provider)
                if _has_api_key(service, creds):
                    return name
            except ValueError:
                pass

    # Fallback: return first available model
    for service in Service:
        if _has_api_key(service, creds):
            service_models = get_models_by_service(service)
            if service_models:
                return service_models[0].id

    return None

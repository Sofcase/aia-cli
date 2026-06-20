# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Model routing logic for LangGraph."""

from typing import Optional
from langchain_core.language_models import BaseChatModel
from aia.core.models import ModelInfo, Service, get_model_by_id, get_default_model
from aia.core.inference import InferenceConfig
from aia.core.inference_adapter import (
    ANTHROPIC_REASONING_BUDGET,
    OLLAMA_REASONING_EFFORT,
    OPENAI_RESPONSES_REASONING,
)
from aia.log import get_logger

_log = get_logger("core.routing")


class ModelRouter:
    """
    Route between different AI models and providers.

    Supports:
    - Google (Gemini models)
    - OpenAI (GPT models)
    - Anthropic (Claude models)
    - Openrouter (multi-provider gateway)
    - Ollama (local models)
    """

    def __init__(
        self,
        google_api_key: Optional[str] = None,
        openai_api_key: Optional[str] = None,
        anthropic_api_key: Optional[str] = None,
        openrouter_api_key: Optional[str] = None,
        ollama_base_url: Optional[str] = None,
        default_model_id: Optional[str] = None,
    ):
        self.google_api_key = google_api_key
        self.openai_api_key = openai_api_key
        self.anthropic_api_key = anthropic_api_key
        self.openrouter_api_key = openrouter_api_key
        self.ollama_base_url = ollama_base_url

        # Determine default model based on what's available
        if default_model_id:
            self.current_model_id = default_model_id
        else:
            # Try to get default from config
            from aia.config.defaults import ProviderCredentials

            _creds = ProviderCredentials(
                google_key=google_api_key,
                openai_key=openai_api_key,
                anthropic_key=anthropic_api_key,
                openrouter_key=openrouter_api_key,
                ollama_url=ollama_base_url,
            )
            default = get_default_model(_creds)
            if default:
                self.current_model_id = default
            elif google_api_key:
                self.current_model_id = "gemini-1.5-flash"
            elif openai_api_key:
                self.current_model_id = "gpt-4-turbo"
            elif anthropic_api_key:
                self.current_model_id = "claude-3-opus-20240229"
            elif openrouter_api_key:
                self.current_model_id = "openai/gpt-4-turbo"
            elif ollama_base_url:
                self.current_model_id = "llama3"
            else:
                raise ValueError(
                    "No API keys or local model URL configured."
                    " Set a provider key or Ollama URL."
                )

        _log.debug("default model resolved to %s", self.current_model_id)
        self._model_cache: dict[tuple, BaseChatModel] = {}

    def get_current_model(self, inference_config: InferenceConfig | None = None) -> BaseChatModel:
        """Get the currently selected model, configured with the given inference settings."""
        return self.get_model_by_id(self.current_model_id, inference_config)

    def set_current_model(self, model_id: str) -> bool:
        """
        Set the current model by ID.

        Args:
            model_id: Model ID to switch to

        Returns:
            True if successful, False if model unavailable
        """
        try:
            # Try to get the model to validate it's available
            self.get_model_by_id(model_id)
            self.current_model_id = model_id
            _log.debug("switched model to %s", model_id)
            return True
        except Exception:
            _log.warning("Failed to switch to model %r", model_id, exc_info=True)
            return False

    def get_model_by_id(
        self, model_id: str, inference_config: InferenceConfig | None = None
    ) -> BaseChatModel:
        """
        Get a model by its ID, configured with the given inference settings.

        Args:
            model_id: Model identifier
            inference_config: Resolved inference settings to apply. None uses provider defaults.

        Returns:
            Configured chat model
        """
        config = inference_config or InferenceConfig()
        cache_key = (model_id, config)

        # Check cache
        if cache_key in self._model_cache:
            _log.debug("model cache hit: %s", model_id)
            return self._model_cache[cache_key]

        # Get model info
        model_info = get_model_by_id(model_id)
        if not model_info:
            raise ValueError(f"Unknown model: {model_id}")

        # Create model
        model = self._create_model(model_info, config)

        # Cache it
        self._model_cache[cache_key] = model
        return model

    def _create_model(
        self, model_info: ModelInfo, inference_config: InferenceConfig
    ) -> BaseChatModel:
        """Create a model instance, translating canonical inference knobs to provider kwargs."""
        service = model_info.service
        _log.debug(
            "creating model %s via %s | temperature=%s max_tokens=%s top_p=%s reasoning_level=%s",
            model_info.id,
            service,
            inference_config.temperature,
            inference_config.max_tokens,
            inference_config.top_p,
            inference_config.reasoning_level,
        )

        kwargs: dict = {}
        if inference_config.temperature is not None:
            kwargs["temperature"] = inference_config.temperature
        if inference_config.max_tokens is not None:
            kwargs["max_tokens"] = inference_config.max_tokens
        if inference_config.top_p is not None:
            kwargs["top_p"] = inference_config.top_p

        if service == Service.GOOGLE:
            from langchain_google_genai import ChatGoogleGenerativeAI

            if not self.google_api_key:
                raise ValueError("GOOGLE_API_KEY not set")
            if inference_config.reasoning_level is not None:
                _log.warning(
                    "reasoning_level is not supported for Google models; ignoring for %r",
                    model_info.id,
                )
            return ChatGoogleGenerativeAI(
                model=model_info.id, google_api_key=self.google_api_key, **kwargs
            )

        elif service == Service.OPENAI:
            from langchain_openai import ChatOpenAI

            if not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY not set")
            if inference_config.reasoning_level is not None:
                # Responses API exposes reasoning summaries as streamable content
                # blocks. temperature/top_p are not accepted by reasoning models.
                kwargs["reasoning"] = OPENAI_RESPONSES_REASONING[inference_config.reasoning_level]
                kwargs["output_version"] = "responses/v1"
                kwargs.pop("temperature", None)
                kwargs.pop("top_p", None)
            return ChatOpenAI(model=model_info.id, api_key=self.openai_api_key, **kwargs)

        elif service == Service.ANTHROPIC:
            from langchain_anthropic import ChatAnthropic

            if not self.anthropic_api_key:
                raise ValueError("ANTHROPIC_API_KEY not set")
            if inference_config.reasoning_level is not None:
                budget = ANTHROPIC_REASONING_BUDGET[inference_config.reasoning_level]
                kwargs["thinking"] = {"type": "enabled", "budget_tokens": budget}
            return ChatAnthropic(model=model_info.id, api_key=self.anthropic_api_key, **kwargs)

        elif service == Service.OPENROUTER:
            from langchain_openai import ChatOpenAI

            if not self.openrouter_api_key:
                raise ValueError("OPENROUTER_API_KEY not set")
            if inference_config.reasoning_level is not None:
                _log.warning(
                    "reasoning_level is not supported for OpenRouter models; ignoring for %r",
                    model_info.id,
                )
            return ChatOpenAI(
                model=model_info.id,
                api_key=self.openrouter_api_key,
                base_url="https://openrouter.ai/api/v1",
                **kwargs,
            )

        elif service == Service.OLLAMA:
            from langchain_ollama import ChatOllama

            if inference_config.reasoning_level is not None:
                kwargs["reasoning"] = OLLAMA_REASONING_EFFORT[inference_config.reasoning_level]
            return ChatOllama(model=model_info.id, base_url=self.ollama_base_url, **kwargs)

        else:
            raise ValueError(f"Unsupported service: {service}")

    # Legacy methods for backward compatibility
    def get_model(self, model_type: str = "default") -> BaseChatModel:
        """Alias for get_current_model(). model_type is reserved for future routing."""
        return self.get_current_model()

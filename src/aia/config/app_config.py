# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Application configuration — assembled once at startup and injected throughout."""

import os
from dataclasses import dataclass

from aia.config.defaults import ProviderCredentials


@dataclass
class AppConfig:
    """Immutable runtime configuration assembled at process startup."""

    creds: ProviderCredentials
    auth_base_url: str
    signup_url: str
    oauth_client_id: str | None


def build_app_config() -> AppConfig:
    """Read environment variables once and return a fully-assembled AppConfig."""
    return AppConfig(
        creds=ProviderCredentials(
            google_key=os.getenv("GOOGLE_API_KEY"),
            openai_key=os.getenv("OPENAI_API_KEY"),
            anthropic_key=os.getenv("ANTHROPIC_API_KEY"),
            openrouter_key=os.getenv("OPENROUTER_API_KEY"),
            # None means "not explicitly configured" — prevents auto-pinging localhost
            ollama_url=os.getenv("OLLAMA_BASE_URL"),
        ),
        auth_base_url=os.getenv("AIA_AUTH_URL", "https://api.aia.example.com"),
        signup_url=os.getenv("AIA_SIGNUP_URL", "https://aia.example.com/signup"),
        oauth_client_id=os.getenv("AIA_CLIENT_ID"),
    )

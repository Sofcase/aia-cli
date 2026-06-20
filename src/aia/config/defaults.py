# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

from dataclasses import dataclass
import os
from pathlib import Path

# Directories
AIA_HOME = Path.home() / ".aia"
CHECKPOINT_DIR = AIA_HOME / "checkpoints"


class Settings:
    """Lazy configuration reader — reads env vars on access, not at import time."""

    @property
    def google_api_key(self) -> str | None:
        return os.getenv("GOOGLE_API_KEY")

    @property
    def openai_api_key(self) -> str | None:
        return os.getenv("OPENAI_API_KEY")

    @property
    def anthropic_api_key(self) -> str | None:
        return os.getenv("ANTHROPIC_API_KEY")

    @property
    def openrouter_api_key(self) -> str | None:
        return os.getenv("OPENROUTER_API_KEY")

    @property
    def ollama_base_url(self) -> str:
        return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    @property
    def oauth_client_id(self) -> str | None:
        return os.getenv("AIA_CLIENT_ID")

    @property
    def community_signup_url(self) -> str:
        # TODO: replace with the real signup URL before launch
        return os.getenv("AIA_SIGNUP_URL", "https://aia.example.com/signup")

    @property
    def community_auth_base_url(self) -> str:
        # TODO: replace with the real backend base URL before launch
        return os.getenv("AIA_AUTH_URL", "https://api.aia.example.com")


settings = Settings()


@dataclass
class ProviderCredentials:
    """API credentials for all providers — created once in main and threaded as one object."""

    google_key: str | None = None
    openai_key: str | None = None
    anthropic_key: str | None = None
    openrouter_key: str | None = None
    ollama_url: str | None = None


# OAuth Device Flow (example endpoints - replace with actual)
OAUTH_DEVICE_AUTH_ENDPOINT = "https://oauth2.googleapis.com/device/code"
OAUTH_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"

# Security
DEFAULT_RESTRICTED_PATHS = ["/", "/etc", "/sys", "/bin", "/sbin", "/usr/bin"]
DEFAULT_DIRECTORY_SCOPE = "./"

# UI
BRAND_NAME = "AIA"
BRAND_TAGLINE = "Intelligent Agent Orchestration"

# Audit log — records every destructive operation attempt
AUDIT_LOG_PATH = AIA_HOME / "audit.log"


def ensure_directories():
    """Create required application directories."""
    AIA_HOME.mkdir(exist_ok=True)
    CHECKPOINT_DIR.mkdir(exist_ok=True)

# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Authentication and token management."""

from aia.auth.auth_client import (
    ActivationError,
    ActivationResult,
    AccountStatus,
    AuthClient,
    NetworkError,
    RealAuthClient,
    RefreshResult,
    RevocationError,
    get_auth_client,
)
from aia.auth.preflight import run_preflight
from aia.auth.token_store import TokenStore

__all__ = [
    "ActivationError",
    "ActivationResult",
    "AccountStatus",
    "AuthClient",
    "NetworkError",
    "RealAuthClient",
    "RefreshResult",
    "RevocationError",
    "TokenStore",
    "get_auth_client",
    "run_preflight",
]

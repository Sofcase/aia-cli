# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Auth client — activation, refresh, and status checks against the AIA backend.

Provides an AuthClient protocol and one production implementation:
  - RealAuthClient: talks to the AIA backend over HTTP.

For tests and local development, use MockAuthClient from
``aia.auth._mock_client`` directly — wire it in via dependency injection.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

import httpx

from aia.log import get_logger

_log = get_logger("auth.auth_client")

OFFLINE_GRACE_DAYS = 14
STATUS_CHECK_INTERVAL_HOURS = 24


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class NetworkError(Exception):
    """Backend is unreachable or timed out."""


class ActivationError(Exception):
    """Activation token is invalid or rejected by the backend."""


class RevocationError(Exception):
    """Backend reports the account or refresh token has been revoked."""


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class ActivationResult:
    access_token: str
    refresh_token: str
    access_expires_at: datetime
    offline_allowed_until: datetime
    user_id: str
    auth_kind: str


@dataclass
class RefreshResult:
    access_token: str
    refresh_token: str
    access_expires_at: datetime
    offline_allowed_until: datetime
    user_id: str
    auth_kind: str


@dataclass
class AccountStatus:
    is_active: bool
    is_revoked: bool
    auth_kind: str


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class AuthClient(Protocol):
    def activate(self, token: str) -> ActivationResult: ...
    def refresh(self, refresh_token: str) -> RefreshResult: ...
    def status(self, access_token: str) -> AccountStatus: ...


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _error_message(response: httpx.Response, default: str) -> str:
    """Return the server's ``message`` field, or *default* if body is not JSON."""
    try:
        return response.json().get("message", default)
    except (json.JSONDecodeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Real HTTP client (used against the live AIA backend)
# ---------------------------------------------------------------------------


class RealAuthClient:
    """HTTP auth client for the AIA backend."""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    def activate(self, token: str) -> ActivationResult:
        try:
            r = httpx.post(
                f"{self._base_url}/activate",
                json={"token": token},
                timeout=10,
            )
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise NetworkError("Cannot reach auth backend") from exc

        if r.status_code in (401, 422):
            detail = _error_message(r, "Invalid or expired activation token")
            raise ActivationError(detail)
        try:
            r.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ActivationError(
                f"Unexpected server response: {exc.response.status_code}"
            ) from exc

        data = r.json()
        return ActivationResult(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            access_expires_at=datetime.fromisoformat(data["access_expires_at"]),
            offline_allowed_until=datetime.fromisoformat(data["offline_allowed_until"]),
            user_id=data["user_id"],
            auth_kind=data["auth_kind"],
        )

    def refresh(self, refresh_token: str) -> RefreshResult:
        try:
            r = httpx.post(
                f"{self._base_url}/refresh",
                json={"refresh_token": refresh_token},
                timeout=10,
            )
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise NetworkError("Cannot reach auth backend") from exc

        if r.status_code == 401:
            detail = _error_message(r, "Token revoked or expired")
            raise RevocationError(detail)
        r.raise_for_status()

        data = r.json()
        return RefreshResult(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            access_expires_at=datetime.fromisoformat(data["access_expires_at"]),
            offline_allowed_until=datetime.fromisoformat(data["offline_allowed_until"]),
            user_id=data["user_id"],
            auth_kind=data["auth_kind"],
        )

    def status(self, access_token: str) -> AccountStatus:
        try:
            r = httpx.get(
                f"{self._base_url}/me",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise NetworkError("Cannot reach auth backend") from exc

        if r.status_code == 401:
            detail = _error_message(r, "Token revoked or expired")
            raise RevocationError(detail)
        r.raise_for_status()
        data = r.json()
        return AccountStatus(
            is_active=data.get("is_active", True),
            is_revoked=data.get("is_revoked", False),
            auth_kind=data["auth_kind"],
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def get_auth_client(base_url: str) -> AuthClient:
    """Return the production auth client for the given base URL."""
    _log.debug("auth: using RealAuthClient, base_url=%s", base_url)
    return RealAuthClient(base_url=base_url)

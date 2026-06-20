# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Secure token storage using system keyring with file-based fallback."""

import json
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import keyring
import keyring.errors
from typing import TYPE_CHECKING

from aia.log import get_logger

if TYPE_CHECKING:
    from aia.ee.telemetry.emitter import TelemetryEmitter

_log = get_logger("auth.token_store")


def _parse_dt(value: str) -> datetime:
    """Parse an ISO timestamp; ensure it is timezone-aware (UTC if naive)."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


_FALLBACK_PATH = Path.home() / ".config" / "aia" / "token.json"


def _fallback_read() -> Optional[str]:
    try:
        return _FALLBACK_PATH.read_text()
    except FileNotFoundError:
        return None
    except OSError as exc:
        _log.debug("Token file read error: %s", exc)
        return None


def _fallback_write(data: str) -> None:
    try:
        _FALLBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
        _FALLBACK_PATH.write_text(data)
        os.chmod(_FALLBACK_PATH, 0o600)
    except OSError as exc:
        _log.debug("Token file write error: %s", exc)
        raise


def _fallback_delete() -> None:
    try:
        _FALLBACK_PATH.unlink(missing_ok=True)
    except OSError as exc:
        _log.debug("Token file delete error: %s", exc)


AuthKind = Literal["community", "business", "enterprise"]


class TokenStore:
    """
    Secure token storage using system keyring.

    Tokens are stored encrypted in Linux Secret Service via keyring.
    Supports enterprise (OAuth device flow) and community/business
    (activation token exchange) auth flows via the ``auth_kind`` field.
    """

    SERVICE_NAME = "aia-cli"

    def __init__(self, username: str = "default", emitter: "Optional[TelemetryEmitter]" = None):
        self.username = username
        self._emitter = emitter

    def store_token(
        self,
        access_token: str,
        token_type: str = "Bearer",
        expires_in: Optional[int] = None,
        refresh_token: Optional[str] = None,
        auth_kind: AuthKind = "community",
        access_expires_at: Optional[str] = None,
        offline_allowed_until: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> None:
        """
        Store authentication tokens securely.

        Args:
            access_token: Access token string.
            token_type: Token type (usually "Bearer").
            expires_in: Token lifetime in seconds (enterprise path).
            refresh_token: Refresh token string.
            auth_kind: Auth source — "community", "business", or "enterprise".
            access_expires_at: Absolute ISO expiry timestamp (community/business
                path; takes precedence over ``expires_in`` when both are given).
            offline_allowed_until: ISO timestamp capping the offline grace window.
            user_id: User identifier returned by the auth backend.
        """
        now = datetime.now(timezone.utc)
        token_data: dict = {
            "access_token": access_token,
            "token_type": token_type,
            "refresh_token": refresh_token,
            "auth_kind": auth_kind,
            "stored_at": now.isoformat(),
            "last_validated_at": now.isoformat(),
        }

        if access_expires_at:
            token_data["expires_at"] = access_expires_at
        elif expires_in:
            token_data["expires_at"] = (now + timedelta(seconds=expires_in)).isoformat()

        if offline_allowed_until:
            token_data["offline_allowed_until"] = offline_allowed_until

        if user_id:
            token_data["user_id"] = user_id

        payload = json.dumps(token_data)
        try:
            keyring.set_password(self.SERVICE_NAME, self.username, payload)
        except Exception:
            _log.debug("Keyring unavailable — storing token in plaintext at %s", _FALLBACK_PATH)
            if self._emitter is not None:
                self._emitter.auth_event("keyring_unavailable")
            _fallback_write(payload)

    def get_token(self, skip_expiry_check: bool = False) -> Optional[dict]:
        """
        Retrieve stored tokens.

        Args:
            skip_expiry_check: When True, return token data even if the access
                token has expired. Used by the auth preflight to decide between
                refresh, offline grace, and re-activation without silently
                deleting state that is still needed for the decision.

        Returns:
            Dictionary with token data, or None if absent or corrupted.
        """
        try:
            token_json = keyring.get_password(self.SERVICE_NAME, self.username)
        except Exception:
            _log.debug("Keyring unavailable — falling back to file store", exc_info=True)
            if self._emitter is not None:
                self._emitter.auth_event("keyring_unavailable")
            token_json = _fallback_read()

        if not token_json:
            return None

        try:
            token_data = json.loads(token_json)
        except (json.JSONDecodeError, ValueError):
            return None

        if skip_expiry_check:
            return token_data

        if "expires_at" in token_data:
            expiry = _parse_dt(token_data["expires_at"])
            if datetime.now(timezone.utc) >= expiry:
                self.delete_token()
                return None

        return token_data

    def get_access_token(self) -> Optional[str]:
        """
        Get just the access token string.

        Returns:
            Access token or None if not found/expired.
        """
        token_data = self.get_token()
        return token_data["access_token"] if token_data else None

    def delete_token(self) -> None:
        """Delete all stored auth state."""
        try:
            keyring.delete_password(self.SERVICE_NAME, self.username)
        except keyring.errors.PasswordDeleteError:
            pass
        except Exception:
            pass
        _fallback_delete()

    def update_last_status_check(self) -> None:
        """Stamp the current time as last_status_check on the stored token."""
        token = self.get_token(skip_expiry_check=True)
        if token is None:
            return
        token["last_status_check"] = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(token)
        try:
            keyring.set_password(self.SERVICE_NAME, self.username, payload)
        except Exception:
            _log.debug("Keyring unavailable — updating last_status_check in file store")
            _fallback_write(payload)

    def is_authenticated(self) -> bool:
        """Check if a valid, unexpired access token is stored."""
        return self.get_access_token() is not None

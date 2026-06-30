# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Secure token storage using a chmod-600 file under ~/.aia/."""

import json
import os
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal, Optional

import httpx
import jwt
from jwt.algorithms import ECAlgorithm

from aia.config.defaults import AIA_HOME
from aia.log import get_logger

if TYPE_CHECKING:
    from aia.ee.telemetry.emitter import TelemetryEmitter

_log = get_logger("auth.token_store")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

TOKEN_PATH = AIA_HOME / "token.json"
JWKS_PATH = AIA_HOME / "jwks.json"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_dt(value: str) -> datetime:
    """Parse an ISO timestamp; ensure it is timezone-aware (UTC if naive)."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _read_token() -> Optional[str]:
    try:
        return TOKEN_PATH.read_text()
    except FileNotFoundError:
        return None
    except OSError as exc:
        _log.debug("Token file read error: %s", exc)
        return None


def _write_token(data: str) -> None:
    try:
        TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(data)
        os.chmod(TOKEN_PATH, 0o600)
    except OSError as exc:
        _log.debug("Token file write error: %s", exc)
        raise


def _delete_token() -> None:
    try:
        TOKEN_PATH.unlink(missing_ok=True)
    except OSError as exc:
        _log.debug("Token file delete error: %s", exc)


def _read_jwks() -> Optional[dict]:
    try:
        return json.loads(JWKS_PATH.read_text())
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        _log.debug("JWKS cache read error: %s", exc)
        return None


def _write_jwks(data: dict) -> None:
    try:
        JWKS_PATH.parent.mkdir(parents=True, exist_ok=True)
        JWKS_PATH.write_text(json.dumps(data))
        os.chmod(JWKS_PATH, 0o600)
    except OSError as exc:
        _log.debug("JWKS cache write error: %s", exc)


def _fetch_jwks(jwks_uri: str) -> Optional[dict]:
    try:
        r = httpx.get(jwks_uri, timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        _log.debug("JWKS fetch failed (%s): %s", jwks_uri, exc)
        return None


def _jwks_uri_from_token(access_token: str) -> Optional[str]:
    """Derive the JWKS URI from the JWT ``iss`` claim."""
    try:
        claims = jwt.decode(
            access_token,
            options={"verify_signature": False},
            algorithms=["ES256"],
        )
        iss = claims.get("iss", "").rstrip("/")
        return f"{iss}/.well-known/jwks.json" if iss else None
    except Exception:
        return None


def _verify_signature(access_token: str, jwks: dict) -> bool:
    """Verify JWT signature against the first matching key in *jwks*."""
    try:
        unverified_header = jwt.get_unverified_header(access_token)
        kid = unverified_header.get("kid")
        keys = jwks.get("keys", [])
        candidates = [k for k in keys if kid is None or k.get("kid") == kid]
        if not candidates:
            _log.debug("JWKS: no matching key for kid=%s", kid)
            return False
        public_key = ECAlgorithm.from_jwk(json.dumps(candidates[0]))
        jwt.decode(
            access_token,
            public_key,
            algorithms=["ES256"],
            options={"verify_aud": False},
        )
        return True
    except jwt.ExpiredSignatureError:
        # Signature is valid — expiry is handled separately.
        return True
    except Exception as exc:
        _log.debug("JWT signature verification failed: %s", exc)
        return False


def _decode_claims(access_token: str) -> Optional[dict]:
    """Decode JWT payload without verifying signature."""
    try:
        return jwt.decode(
            access_token,
            options={"verify_signature": False},
            algorithms=["ES256"],
        )
    except Exception as exc:
        _log.debug("JWT decode failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

AuthKind = Literal["community", "business", "enterprise"]


# ---------------------------------------------------------------------------
# TokenStore
# ---------------------------------------------------------------------------


class TokenStore:
    """
    Secure token storage using chmod-600 files under ``~/.aia/``.

    The access token (a JWT) is stored raw.  Claims are decoded on read,
    so the file stays minimal:  access_token + refresh_token + metadata.

    Signature verification uses a locally-cached JWKS (``~/.aia/jwks.json``).
    On first use, or after a verification failure (key rotation), the JWKS is
    fetched from the issuer's well-known endpoint and the cache is refreshed.
    If the network is unavailable and no cache exists, signature verification
    is skipped and the backend remains the authoritative trust boundary.
    """

    def __init__(self, username: str = "default", emitter: "Optional[TelemetryEmitter]" = None):
        self._emitter = emitter

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def store_token(
        self,
        access_token: str,
        refresh_token: Optional[str] = None,
        # Remaining kwargs accepted for call-site compatibility but ignored —
        # all claims live in the JWT itself.
        **_kwargs,
    ) -> None:
        """
        Persist the JWT access token and opaque refresh token.

        All entitlement claims (expiry, auth_kind, offline_allowed_until,
        user_id) are read directly from the JWT on retrieval — they are not
        duplicated in the file.
        """
        payload = json.dumps(
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "stored_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        _write_token(payload)

    def cache_jwks(self, access_token: str) -> None:
        """Fetch and cache the JWKS for the issuer of *access_token*."""
        uri = _jwks_uri_from_token(access_token)
        if not uri:
            _log.debug("JWKS: could not derive URI from token")
            return
        jwks = _fetch_jwks(uri)
        if jwks:
            _write_jwks(jwks)
            _log.debug("JWKS: cached from %s", uri)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_token(self, skip_expiry_check: bool = False) -> Optional[dict]:
        """
        Retrieve stored token data, enriched with JWT claims.

        The returned dict contains all fields that preflight and callers
        expect: ``access_token``, ``refresh_token``, ``auth_kind``,
        ``expires_at``, ``offline_allowed_until``, ``user_id``, plus any
        stored metadata (``stored_at``, ``last_status_check``).

        Args:
            skip_expiry_check: When True, return data even if the access
                token is expired.  Used by preflight to inspect state before
                deciding between refresh, offline grace, or re-activation.

        Returns:
            Enriched token dict, or None if absent, corrupted, or expired.
        """
        raw = _read_token()
        if not raw:
            return None

        try:
            stored = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return None

        access_token = stored.get("access_token")
        if not access_token:
            return None

        claims = _decode_claims(access_token)
        if claims is None:
            return None

        # Verify signature against cached JWKS; refresh cache on failure.
        self._verify_or_refresh_jwks(access_token)

        # Build a unified dict — JWT claims take precedence over stored fields.
        token_data: dict = {**stored}

        exp = claims.get("exp")
        if exp is not None:
            token_data["expires_at"] = datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()

        for claim in ("auth_kind", "offline_allowed_until", "user_id"):
            if claim in claims:
                token_data[claim] = claims[claim]

        if not skip_expiry_check and "expires_at" in token_data:
            if datetime.now(timezone.utc) >= _parse_dt(token_data["expires_at"]):
                self.delete_token()
                return None

        return token_data

    def get_access_token(self) -> Optional[str]:
        """Return just the access token string, or None if absent/expired."""
        token_data = self.get_token()
        return token_data["access_token"] if token_data else None

    # ------------------------------------------------------------------
    # Delete / update
    # ------------------------------------------------------------------

    def delete_token(self) -> None:
        """Delete all stored auth state (token file only; JWKS is retained)."""
        _delete_token()

    def update_last_status_check(self) -> None:
        """Stamp the current time as last_status_check on the stored token."""
        raw = _read_token()
        if raw is None:
            return
        try:
            stored = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return
        stored["last_status_check"] = datetime.now(timezone.utc).isoformat()
        _write_token(json.dumps(stored))

    def is_authenticated(self) -> bool:
        """Return True if a valid, unexpired access token is stored."""
        return self.get_access_token() is not None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _verify_or_refresh_jwks(self, access_token: str) -> None:
        """
        Verify the JWT signature against the cached JWKS.

        On failure (invalid sig or no cache), re-fetch the JWKS from the
        issuer's well-known endpoint and retry once.  If the network is
        unavailable, verification is skipped — the backend remains the
        authoritative trust boundary on the next refresh or status check.
        """
        jwks = _read_jwks()

        if jwks is not None:
            if _verify_signature(access_token, jwks):
                return
            _log.warning("JWKS: signature verification failed — refreshing cache")

        # No cache or stale key — attempt to re-fetch.
        uri = _jwks_uri_from_token(access_token)
        if uri:
            fresh = _fetch_jwks(uri)
            if fresh:
                _write_jwks(fresh)
                if not _verify_signature(access_token, fresh):
                    _log.warning(
                        "JWKS: signature invalid after cache refresh — token may be forged"
                    )
                return

        _log.debug("JWKS: no cache and fetch unavailable — skipping signature verification")

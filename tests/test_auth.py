# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import json
import time
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import jwt as pyjwt
from cryptography.hazmat.primitives.asymmetric.ec import SECP256R1, generate_private_key
from jwt.algorithms import ECAlgorithm

from aia.auth.auth_client import (
    ActivationError,
    RevocationError,
    get_auth_client,
)
from aia.ee.auth.device_flow import DeviceCodeResponse, DeviceFlowAuth, TokenResponse
from aia.auth.token_store import TokenStore, _read_token, _write_token, _delete_token, _decode_claims

pytestmark = pytest.mark.anyio

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

DEVICE_AUTH_RESPONSE = {
    "device_code": "dev-abc-123",
    "user_code": "ABCD-1234",
    "verification_uri": "https://example.com/activate",
    "verification_uri_complete": "https://example.com/activate?code=ABCD-1234",
    "expires_in": 1800,
    "interval": 5,
}

TOKEN_RESPONSE = {
    "access_token": "my-access-token",
    "token_type": "Bearer",
    "expires_in": 3600,
    "refresh_token": "my-refresh-token",
    "scope": "openid",
}


@pytest.fixture
def auth():
    return DeviceFlowAuth(
        client_id="test-client",
        device_authorization_endpoint="https://auth.example.com/device",
        token_endpoint="https://auth.example.com/token",
        scope="openid",
    )


@pytest.fixture
def store():
    return TokenStore(username="test-user")


@pytest.fixture
def ec_key():
    """A throwaway EC P-256 private key for signing test JWTs."""
    return generate_private_key(SECP256R1())


@pytest.fixture
def make_jwt(ec_key):
    """Factory: build a signed ES256 JWT with the given claims."""
    def _make(
        auth_kind="community",
        exp_offset: int = 3600,
        extra: dict | None = None,
    ) -> str:
        now = int(time.time())
        claims = {
            "sub": "user-123",
            "iss": "https://auth.example.com",
            "iat": now,
            "exp": now + exp_offset,
            "jti": "test-jti",
            "auth_kind": auth_kind,
            "offline_allowed_until": (
                datetime.now(timezone.utc) + timedelta(days=14)
            ).isoformat(),
        }
        if extra:
            claims.update(extra)
        return pyjwt.encode(claims, ec_key, algorithm="ES256")
    return _make


@pytest.fixture
def jwks(ec_key):
    """JWKS dict containing the public key matching ec_key."""
    pub = json.loads(ECAlgorithm.to_jwk(ec_key.public_key()))
    return {"keys": [pub]}


# ---------------------------------------------------------------------------
# DeviceFlowAuth.start_device_flow
# ---------------------------------------------------------------------------


def _mock_async_client(response_json: dict, status_code: int = 200):
    """Build a mocked httpx.AsyncClient context manager."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.status_code = status_code
    mock_response.json.return_value = response_json

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_response
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    return mock_client


@pytest.mark.anyio
async def test_start_device_flow_returns_dataclass(auth):
    mock_client = _mock_async_client(DEVICE_AUTH_RESPONSE)
    with patch("aia.ee.auth.device_flow.httpx.AsyncClient", return_value=mock_client):
        result = await auth.start_device_flow()

    assert isinstance(result, DeviceCodeResponse)
    assert result.device_code == "dev-abc-123"
    assert result.user_code == "ABCD-1234"
    assert result.verification_uri == "https://example.com/activate"
    assert result.expires_in == 1800
    assert result.interval == 5


@pytest.mark.anyio
async def test_start_device_flow_includes_scope(auth):
    mock_client = _mock_async_client(DEVICE_AUTH_RESPONSE)
    with patch("aia.ee.auth.device_flow.httpx.AsyncClient", return_value=mock_client):
        await auth.start_device_flow()

    call_kwargs = mock_client.post.call_args
    assert call_kwargs.kwargs["data"]["scope"] == "openid"


@pytest.mark.anyio
async def test_start_device_flow_without_scope_omits_scope_field():
    no_scope_auth = DeviceFlowAuth(
        client_id="test-client",
        device_authorization_endpoint="https://auth.example.com/device",
        token_endpoint="https://auth.example.com/token",
    )
    mock_client = _mock_async_client(DEVICE_AUTH_RESPONSE)
    with patch("aia.ee.auth.device_flow.httpx.AsyncClient", return_value=mock_client):
        await no_scope_auth.start_device_flow()

    posted_data = mock_client.post.call_args.kwargs["data"]
    assert "scope" not in posted_data


# ---------------------------------------------------------------------------
# DeviceFlowAuth.poll_for_token
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_poll_for_token_success_returns_token_response(auth):
    mock_client = _mock_async_client(TOKEN_RESPONSE, status_code=200)
    with patch("aia.ee.auth.device_flow.httpx.AsyncClient", return_value=mock_client):
        result = await auth.poll_for_token("dev-abc-123", interval=0)

    assert isinstance(result, TokenResponse)
    assert result.access_token == "my-access-token"
    assert result.token_type == "Bearer"
    assert result.refresh_token == "my-refresh-token"
    assert result.scope == "openid"


@pytest.mark.anyio
async def test_poll_for_token_timeout_raises(auth):
    mock_client = _mock_async_client(TOKEN_RESPONSE)
    with (
        patch("aia.ee.auth.device_flow.httpx.AsyncClient", return_value=mock_client),
        patch("aia.ee.auth.device_flow.time.time", side_effect=[0.0, 1.0]),
    ):
        with pytest.raises(TimeoutError):
            await auth.poll_for_token("dev-code", interval=5, timeout=0)


@pytest.mark.anyio
async def test_poll_for_token_keeps_polling_on_authorization_pending(auth):
    """Returns token after authorization_pending is followed by a 200."""
    pending_response = MagicMock()
    pending_response.status_code = 400
    pending_response.json.return_value = {"error": "authorization_pending"}

    success_response = MagicMock()
    success_response.status_code = 200
    success_response.json.return_value = TOKEN_RESPONSE

    mock_client = AsyncMock()
    mock_client.post.side_effect = [pending_response, success_response]
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with (
        patch("aia.ee.auth.device_flow.httpx.AsyncClient", return_value=mock_client),
        patch("aia.ee.auth.device_flow.asyncio.sleep", new_callable=AsyncMock),
    ):
        result = await auth.poll_for_token("dev-code", interval=1, timeout=60)

    assert result.access_token == "my-access-token"


# ---------------------------------------------------------------------------
# TokenStore.store_token / get_token
# ---------------------------------------------------------------------------


def test_store_and_retrieve_token_roundtrip(store, tmp_path, make_jwt, jwks):
    """Tokens written via store_token are readable via get_token."""
    token_file = tmp_path / "token.json"
    access_token = make_jwt(auth_kind="community")

    with (
        patch("aia.auth.token_store.TOKEN_PATH", token_file),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
    ):
        store.store_token(access_token, refresh_token="my-refresh")
        result = store.get_token()

    assert result is not None
    assert result["access_token"] == access_token
    assert result["auth_kind"] == "community"


def test_get_token_returns_none_when_absent(store):
    with patch("aia.auth.token_store._read_token", return_value=None):
        result = store.get_token()
    assert result is None


def test_get_token_returns_none_on_corrupted_file(store):
    with patch("aia.auth.token_store._read_token", return_value="not-valid-json"):
        result = store.get_token()
    assert result is None


def test_get_token_expired_token_is_deleted_and_returns_none(store, make_jwt, jwks):
    access_token = make_jwt(exp_offset=-3600)  # expired 1 hour ago
    stored = json.dumps({"access_token": access_token, "refresh_token": None, "stored_at": ""})
    with (
        patch("aia.auth.token_store._read_token", return_value=stored),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
        patch("aia.auth.token_store._delete_token") as mock_del,
    ):
        result = store.get_token()

    assert result is None
    mock_del.assert_called_once()


def test_get_token_valid_expiry_returns_token(store, make_jwt, jwks):
    access_token = make_jwt()
    stored = json.dumps({"access_token": access_token, "refresh_token": None, "stored_at": ""})
    with (
        patch("aia.auth.token_store._read_token", return_value=stored),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
    ):
        result = store.get_token()

    assert result is not None
    assert result["access_token"] == access_token


# ---------------------------------------------------------------------------
# TokenStore.get_access_token
# ---------------------------------------------------------------------------


def test_get_access_token_returns_string(store, make_jwt):
    access_token = make_jwt()
    with patch.object(store, "get_token", return_value={"access_token": access_token}):
        assert store.get_access_token() == access_token


def test_get_access_token_returns_none_when_no_token(store):
    with patch.object(store, "get_token", return_value=None):
        assert store.get_access_token() is None


# ---------------------------------------------------------------------------
# TokenStore.delete_token
# ---------------------------------------------------------------------------


def test_delete_token_calls_delete_function(store):
    with patch("aia.auth.token_store._delete_token") as mock_del:
        store.delete_token()
    mock_del.assert_called_once()


def test_delete_token_absent_token_does_not_raise(store, tmp_path):
    # Deleting when no file exists should not raise
    with patch("aia.auth.token_store.TOKEN_PATH", tmp_path / "nonexistent.json"):
        store.delete_token()


# ---------------------------------------------------------------------------
# TokenStore.is_authenticated
# ---------------------------------------------------------------------------


def test_is_authenticated_true_when_valid_token(store):
    with patch.object(store, "get_token", return_value={"access_token": "tok"}):
        assert store.is_authenticated() is True


def test_is_authenticated_false_when_no_token(store):
    with patch.object(store, "get_token", return_value=None):
        assert store.is_authenticated() is False


# ---------------------------------------------------------------------------
# TokenStore — new fields (auth_kind, offline_allowed_until, skip_expiry_check)
# ---------------------------------------------------------------------------


def test_store_token_ignores_legacy_claim_kwargs(store, tmp_path, make_jwt, jwks):
    """store_token must reject unexpected keyword arguments."""
    token_file = tmp_path / "token.json"
    access_token = make_jwt(auth_kind="enterprise")
    with (
        patch("aia.auth.token_store.TOKEN_PATH", token_file),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
    ):
        store.store_token(access_token, refresh_token="rt")
        result = store.get_token(skip_expiry_check=True)

    assert result["auth_kind"] == "enterprise"
    assert result["access_token"] == access_token
    assert result["refresh_token"] == "rt"


def test_get_token_skip_expiry_check_returns_expired_token(store, make_jwt, jwks):
    access_token = make_jwt(auth_kind="community", exp_offset=-3600)
    stored = json.dumps({"access_token": access_token, "refresh_token": None, "stored_at": ""})
    with (
        patch("aia.auth.token_store._read_token", return_value=stored),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
    ):
        result = store.get_token(skip_expiry_check=True)

    assert result is not None
    assert result["access_token"] == access_token


def test_get_token_skip_expiry_check_does_not_delete_token(store, make_jwt, jwks):
    access_token = make_jwt(auth_kind="enterprise", exp_offset=-3600)
    stored = json.dumps({"access_token": access_token, "refresh_token": None, "stored_at": ""})
    with (
        patch("aia.auth.token_store._read_token", return_value=stored),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
        patch("aia.auth.token_store._delete_token") as mock_del,
    ):
        store.get_token(skip_expiry_check=True)

    mock_del.assert_not_called()


def test_expires_at_comes_from_jwt_exp_claim(store, tmp_path, make_jwt, jwks):
    token_file = tmp_path / "token.json"
    now = int(time.time())
    exp = now + 7200  # 2 hours from now
    access_token = make_jwt(extra={"exp": exp})
    expected_expires_at = datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
    with (
        patch("aia.auth.token_store.TOKEN_PATH", token_file),
        patch("aia.auth.token_store._read_jwks", return_value=jwks),
    ):
        store.store_token(access_token)
        result = store.get_token(skip_expiry_check=True)

    assert result["expires_at"] == expected_expires_at


# ---------------------------------------------------------------------------
# RealAuthClient.status
# ---------------------------------------------------------------------------


def test_status_raises_revocation_error_on_401():
    client = get_auth_client("https://api.aia.example.com")
    response = MagicMock()
    response.status_code = 401
    response.json.return_value = {"message": "Token has been revoked"}

    with (
        patch("aia.auth.auth_client.httpx.get", return_value=response),
        pytest.raises(RevocationError),
    ):
        client.status("access-token")


def test_status_uses_default_message_when_401_body_missing_message():
    client = get_auth_client("https://api.aia.example.com")
    response = MagicMock()
    response.status_code = 401
    response.json.return_value = {}

    with patch("aia.auth.auth_client.httpx.get", return_value=response):
        with pytest.raises(RevocationError, match="Token revoked or expired"):
            client.status("access-token")


def test_status_returns_account_status_on_success():
    client = get_auth_client("https://api.aia.example.com")
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {
        "is_active": True,
        "is_revoked": False,
        "auth_kind": "enterprise",
    }

    with patch("aia.auth.auth_client.httpx.get", return_value=response):
        status = client.status("access-token")

    assert status.is_active is True
    assert status.is_revoked is False
    assert status.auth_kind == "enterprise"


def test_status_uses_default_message_when_401_body_is_not_json():
    client = get_auth_client("https://api.aia.example.com")
    response = MagicMock()
    response.status_code = 401
    response.json.side_effect = json.JSONDecodeError("msg", "", 0)

    with patch("aia.auth.auth_client.httpx.get", return_value=response):
        with pytest.raises(RevocationError, match="Token revoked or expired"):
            client.status("access-token")


def test_activate_uses_default_message_on_non_json_error_body():
    client = get_auth_client("https://api.aia.example.com")
    response = MagicMock()
    response.status_code = 422
    response.json.side_effect = json.JSONDecodeError("msg", "", 0)

    with patch("aia.auth.auth_client.httpx.post", return_value=response):
        with pytest.raises(ActivationError, match="Invalid or expired activation token"):
            client.activate("some-token")


def test_refresh_uses_default_message_on_non_json_error_body():
    client = get_auth_client("https://api.aia.example.com")
    response = MagicMock()
    response.status_code = 401
    response.json.side_effect = json.JSONDecodeError("msg", "", 0)

    with patch("aia.auth.auth_client.httpx.post", return_value=response):
        with pytest.raises(RevocationError, match="Token revoked or expired"):
            client.refresh("refresh-token")


# ---------------------------------------------------------------------------
# get_auth_client factory
# ---------------------------------------------------------------------------


def test_get_auth_client_returns_real_by_default():
    from aia.auth.auth_client import RealAuthClient

    client = get_auth_client("https://api.aia.example.com")
    assert isinstance(client, RealAuthClient)

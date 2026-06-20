# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import json
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from aia.auth.auth_client import (
    get_auth_client,
)
from aia.ee.auth.device_flow import DeviceCodeResponse, DeviceFlowAuth, TokenResponse
from aia.auth.token_store import TokenStore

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


def test_store_and_retrieve_token_roundtrip(store):
    """Tokens written via store_token are readable via get_token."""
    storage: dict = {}

    def fake_set(service, username, value):
        storage[(service, username)] = value

    def fake_get(service, username):
        return storage.get((service, username))

    with (
        patch("aia.auth.token_store.keyring.set_password", side_effect=fake_set),
        patch("aia.auth.token_store.keyring.get_password", side_effect=fake_get),
    ):
        store.store_token("my-token", token_type="Bearer", expires_in=3600)
        result = store.get_token()

    assert result is not None
    assert result["access_token"] == "my-token"
    assert result["token_type"] == "Bearer"


def test_get_token_returns_none_when_absent(store):
    with patch("aia.auth.token_store.keyring.get_password", return_value=None):
        result = store.get_token()
    assert result is None


def test_get_token_returns_none_on_keyring_exception(store):
    with (
        patch(
            "aia.auth.token_store.keyring.get_password", side_effect=Exception("no keyring backend")
        ),
        patch("aia.auth.token_store._fallback_read", return_value=None),
    ):
        result = store.get_token()
    assert result is None


def test_get_token_expired_token_is_deleted_and_returns_none(store):
    expired_at = (datetime.utcnow() - timedelta(hours=1)).isoformat()
    token_data = {
        "access_token": "old-token",
        "token_type": "Bearer",
        "stored_at": datetime.utcnow().isoformat(),
        "expires_at": expired_at,
    }
    with (
        patch("aia.auth.token_store.keyring.get_password", return_value=json.dumps(token_data)),
        patch("aia.auth.token_store.keyring.delete_password") as mock_del,
    ):
        result = store.get_token()

    assert result is None
    mock_del.assert_called_once()


def test_get_token_valid_expiry_returns_token(store):
    future = (datetime.utcnow() + timedelta(hours=1)).isoformat()
    token_data = {
        "access_token": "valid-token",
        "token_type": "Bearer",
        "stored_at": datetime.utcnow().isoformat(),
        "expires_at": future,
    }
    with patch("aia.auth.token_store.keyring.get_password", return_value=json.dumps(token_data)):
        result = store.get_token()

    assert result is not None
    assert result["access_token"] == "valid-token"


# ---------------------------------------------------------------------------
# TokenStore.get_access_token
# ---------------------------------------------------------------------------


def test_get_access_token_returns_string(store):
    token_data = {"access_token": "tok-123", "token_type": "Bearer"}
    with patch.object(store, "get_token", return_value=token_data):
        assert store.get_access_token() == "tok-123"


def test_get_access_token_returns_none_when_no_token(store):
    with patch.object(store, "get_token", return_value=None):
        assert store.get_access_token() is None


# ---------------------------------------------------------------------------
# TokenStore.delete_token
# ---------------------------------------------------------------------------


def test_delete_token_calls_keyring_delete(store):
    with patch("aia.auth.token_store.keyring.delete_password") as mock_del:
        store.delete_token()
    mock_del.assert_called_once_with(TokenStore.SERVICE_NAME, "test-user")


def test_delete_token_absent_token_does_not_raise(store):
    import keyring.errors

    with patch(
        "aia.auth.token_store.keyring.delete_password",
        side_effect=keyring.errors.PasswordDeleteError("not found"),
    ):
        # Should not raise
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


def test_store_token_persists_auth_kind(store):
    storage: dict = {}

    def fake_set(service, username, value):
        storage[(service, username)] = value

    def fake_get(service, username):
        return storage.get((service, username))

    with (
        patch("aia.auth.token_store.keyring.set_password", side_effect=fake_set),
        patch("aia.auth.token_store.keyring.get_password", side_effect=fake_get),
    ):
        store.store_token("tok", auth_kind="enterprise")
        result = store.get_token(skip_expiry_check=True)

    assert result["auth_kind"] == "enterprise"


def test_store_token_persists_offline_allowed_until(store):
    storage: dict = {}

    def fake_set(service, username, value):
        storage[(service, username)] = value

    def fake_get(service, username):
        return storage.get((service, username))

    offline_ts = (datetime.utcnow() + timedelta(days=14)).isoformat()
    with (
        patch("aia.auth.token_store.keyring.set_password", side_effect=fake_set),
        patch("aia.auth.token_store.keyring.get_password", side_effect=fake_get),
    ):
        store.store_token("tok", offline_allowed_until=offline_ts)
        result = store.get_token(skip_expiry_check=True)

    assert result["offline_allowed_until"] == offline_ts


def test_get_token_skip_expiry_check_returns_expired_token(store):
    expired_at = (datetime.utcnow() - timedelta(hours=1)).isoformat()
    token_data = {
        "access_token": "old-token",
        "token_type": "Bearer",
        "auth_kind": "community",
        "expires_at": expired_at,
    }
    with patch("aia.auth.token_store.keyring.get_password", return_value=json.dumps(token_data)):
        result = store.get_token(skip_expiry_check=True)

    assert result is not None
    assert result["access_token"] == "old-token"


def test_get_token_skip_expiry_check_does_not_delete_token(store):
    expired_at = (datetime.utcnow() - timedelta(hours=1)).isoformat()
    token_data = {
        "access_token": "old-token",
        "token_type": "Bearer",
        "auth_kind": "enterprise",
        "expires_at": expired_at,
    }
    with (
        patch("aia.auth.token_store.keyring.get_password", return_value=json.dumps(token_data)),
        patch("aia.auth.token_store.keyring.delete_password") as mock_del,
    ):
        store.get_token(skip_expiry_check=True)

    mock_del.assert_not_called()


def test_store_token_access_expires_at_takes_precedence_over_expires_in(store):
    storage: dict = {}

    def fake_set(service, username, value):
        storage[(service, username)] = value

    def fake_get(service, username):
        return storage.get((service, username))

    future = (datetime.utcnow() + timedelta(hours=2)).isoformat()
    with (
        patch("aia.auth.token_store.keyring.set_password", side_effect=fake_set),
        patch("aia.auth.token_store.keyring.get_password", side_effect=fake_get),
    ):
        store.store_token("tok", expires_in=3600, access_expires_at=future)
        result = store.get_token(skip_expiry_check=True)

    assert result["expires_at"] == future


# ---------------------------------------------------------------------------
# get_auth_client factory
# ---------------------------------------------------------------------------


def test_get_auth_client_returns_real_by_default():
    from aia.auth.auth_client import RealAuthClient

    client = get_auth_client("https://api.aia.example.com")
    assert isinstance(client, RealAuthClient)

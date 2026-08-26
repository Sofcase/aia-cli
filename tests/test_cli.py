# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""CLI integration tests using Typer's CliRunner."""

from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from aia import __version__
from aia.auth.auth_client import NetworkError, RevocationError
from aia.cli.main import app
from aia.config.app_config import AppConfig
from aia.config.defaults import ProviderCredentials

runner = CliRunner()

_FAKE_APP_CFG = AppConfig(
    creds=ProviderCredentials(),
    auth_base_url="https://api.test.example.com",
    signup_url="https://test.example.com/signup",
    oauth_client_id=None,
)


# ---------------------------------------------------------------------------
# Top-level flags
# ---------------------------------------------------------------------------


def test_version_flag_shows_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_help_flag_exits_zero():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0


# ---------------------------------------------------------------------------
# --models flag
# ---------------------------------------------------------------------------


def test_models_flag_exits_zero():
    with (patch("aia.cli.headless.show_models_list") as mock_list,):
        result = runner.invoke(app, ["--models"])

    assert result.exit_code == 0
    mock_list.assert_called_once()


# ---------------------------------------------------------------------------
# headless mode (--prompt / -p flag)
# ---------------------------------------------------------------------------


def test_chat_headless_mode_invokes_run_headless():
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.headless.run_headless_mode", return_value=0) as mock_headless,
    ):
        result = runner.invoke(app, ["--prompt", "hello world"])

    assert result.exit_code == 0
    mock_headless.assert_called_once()
    # Second positional arg is the prompt text
    assert mock_headless.call_args.args[1] == "hello world"


def test_chat_headless_propagates_nonzero_exit_code():
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.headless.run_headless_mode", return_value=1),
    ):
        result = runner.invoke(app, ["--prompt", "failing prompt"])

    assert result.exit_code == 1


def test_chat_headless_passes_model_flag():
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.headless.run_headless_mode", return_value=0) as mock_headless,
    ):
        result = runner.invoke(app, ["--prompt", "hello", "--model", "gpt-4-turbo"])

    assert result.exit_code == 0
    assert mock_headless.call_args.kwargs.get("model_id") == "gpt-4-turbo"


# ---------------------------------------------------------------------------
# batch mode (--input flag)
# ---------------------------------------------------------------------------


def test_chat_batch_mode_invokes_run_batch(tmp_path):
    prompts = tmp_path / "prompts.txt"
    prompts.write_text("hello\nworld\n")
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.headless.run_batch_mode", return_value=0) as mock_batch,
    ):
        result = runner.invoke(app, ["--input", str(prompts)])

    assert result.exit_code == 0
    mock_batch.assert_called_once()


def test_chat_batch_mode_passes_output_flag(tmp_path):
    prompts = tmp_path / "prompts.txt"
    prompts.write_text("hello\n")
    output_path = str(tmp_path / "out.txt")
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.headless.run_batch_mode", return_value=0) as mock_batch,
    ):
        runner.invoke(app, ["--input", str(prompts), "--output", output_path])

    # Third positional arg to run_batch_mode is the output file
    assert mock_batch.call_args.args[2] == output_path


# ---------------------------------------------------------------------------
# interactive mode (no prompt, tty-like stdin)
# ---------------------------------------------------------------------------


def test_chat_no_prompt_enters_interactive_mode():
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.main.os.isatty", return_value=True),
        patch("aia.cli.main.TelemetryEmitter") as mock_emitter_cls,
        patch("aia.ui.tui.AiaApp") as mock_app_cls,
    ):
        mock_emitter = MagicMock()
        mock_emitter_cls.return_value = mock_emitter
        mock_app_cls.return_value.run.return_value = None
        result = runner.invoke(app, [])

    assert result.exit_code == 0
    mock_app_cls.assert_called_once()


def test_chat_interactive_mode_passes_provider_credentials_object():
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.main.os.isatty", return_value=True),
        patch("aia.cli.main.TelemetryEmitter"),
        patch("aia.ui.tui.AiaApp") as mock_app_cls,
    ):
        mock_app_cls.return_value.run.return_value = None
        runner.invoke(app, [])

    positional_args = mock_app_cls.call_args.args
    # AiaApp(ctrl) — credentials are embedded in the SessionController
    from aia.ui.session_ctrl import SessionController

    assert len(positional_args) >= 1
    ctrl = positional_args[0]
    assert isinstance(ctrl, SessionController)
    assert isinstance(ctrl._creds, ProviderCredentials)


# ---------------------------------------------------------------------------
# login command wiring
# ---------------------------------------------------------------------------


def test_login_command_dispatches_login_command():
    with patch("aia.cli.main.login_command") as mock_login:
        result = runner.invoke(app, ["login"])
    assert result.exit_code == 0
    mock_login.assert_called_once()


# ---------------------------------------------------------------------------
# main callback — interactive fallback (no subcommand)
# ---------------------------------------------------------------------------


def test_main_callback_interactive_fallback():
    with (
        patch("aia.auth.preflight.run_preflight"),
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.main.TelemetryEmitter") as mock_emitter_cls,
        patch("aia.ui.tui.AiaApp") as mock_app_cls,
    ):
        mock_emitter_cls.return_value = MagicMock()
        mock_app_cls.return_value.run.return_value = None
        result = runner.invoke(app, [])

    assert result.exit_code == 0
    mock_app_cls.assert_called_once()


# ---------------------------------------------------------------------------
# Preflight gate — community auth enforcement
# ---------------------------------------------------------------------------


def _patch_preflight_passes():
    """Patch run_preflight to be a no-op (auth passes)."""
    return patch("aia.auth.preflight.run_preflight")


def _patch_preflight_exits(code: int = 1):
    """Patch run_preflight to raise typer.Exit, simulating auth failure."""
    import typer

    def _fail(console, tui, app_cfg):
        raise typer.Exit(code)

    return patch("aia.auth.preflight.run_preflight", side_effect=_fail)


def test_chat_preflight_called_before_headless():
    with (
        _patch_preflight_passes() as mock_preflight,
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.headless.run_headless_mode", return_value=0),
    ):
        result = runner.invoke(app, ["--prompt", "hello"])

    assert result.exit_code == 0
    mock_preflight.assert_called_once()


def test_chat_preflight_called_before_interactive():
    with (
        _patch_preflight_passes() as mock_preflight,
        patch("aia.cli.main.ensure_directories"),
        patch("aia.cli.main.os.isatty", return_value=True),
        patch("aia.cli.main.TelemetryEmitter", return_value=MagicMock()),
        patch("aia.ui.tui.AiaApp") as mock_app_cls,
    ):
        mock_app_cls.return_value.run.return_value = None
        result = runner.invoke(app, [])

    assert result.exit_code == 0
    mock_preflight.assert_called_once()


def test_models_flag_bypasses_preflight():
    with (
        patch("aia.auth.preflight.run_preflight") as mock_preflight,
        patch("aia.cli.headless.show_models_list"),
    ):
        result = runner.invoke(app, ["--models"])

    assert result.exit_code == 0
    mock_preflight.assert_not_called()


def test_failed_preflight_exits_nonzero_for_chat():
    with (
        _patch_preflight_exits(1),
        patch("aia.cli.main.ensure_directories"),
    ):
        result = runner.invoke(app, ["--prompt", "hello"])

    assert result.exit_code == 1


def test_login_command_bypasses_preflight():
    """login is exempt — no preflight should be called."""
    with patch("aia.cli.main.login_command") as mock_login:
        result = runner.invoke(app, ["login"])

    assert result.exit_code == 0
    mock_login.assert_called_once()


def test_version_flag_bypasses_preflight():
    """--version is exempt — no preflight should be called."""
    with patch("aia.auth.preflight.run_preflight") as mock_preflight:
        result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    mock_preflight.assert_not_called()


# ---------------------------------------------------------------------------
# Preflight unit tests — run_preflight decision tree
# ---------------------------------------------------------------------------


def test_preflight_passes_when_token_valid():
    import datetime as dt

    from rich.console import Console

    from aia.auth.preflight import run_preflight

    future = (dt.datetime.now(tz=dt.UTC) + dt.timedelta(hours=1)).isoformat()
    recent = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(minutes=30)).isoformat()
    token = {
        "access_token": "tok",
        "expires_at": future,
        "auth_kind": "community",
        "last_status_check": recent,  # within 24-hour interval — no status call expected
    }

    tui = MagicMock()
    with patch("aia.auth.preflight.TokenStore") as MockStore:
        MockStore.return_value.get_token.return_value = token
        run_preflight(Console(), tui, _FAKE_APP_CFG)  # must not raise

    tui.show_error.assert_not_called()


def test_preflight_triggers_activation_when_no_token():
    from rich.console import Console

    from aia.auth.preflight import run_preflight

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore") as MockStore,
        patch("aia.auth.preflight._run_activation_flow") as mock_activate,
    ):
        MockStore.return_value.get_token.return_value = None
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    mock_activate.assert_called_once()


def test_preflight_refreshes_expired_token():
    import datetime as dt

    from rich.console import Console

    from aia.auth.auth_client import RefreshResult
    from aia.auth.preflight import run_preflight

    past = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(hours=1)).isoformat()
    now = dt.datetime.now(tz=dt.UTC)
    token = {
        "access_token": "old",
        "expires_at": past,
        "refresh_token": "rt",
        "auth_kind": "community",
    }
    refresh_result = RefreshResult(
        access_token="new-tok",
        refresh_token="rt",
        access_expires_at=now + dt.timedelta(hours=1),
        offline_allowed_until=now + dt.timedelta(days=14),
        user_id="u1",
        auth_kind="community",
    )

    tui = MagicMock()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.refresh.return_value = refresh_result

    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    mock_store.store_token.assert_called_once()
    tui.show_error.assert_not_called()


def test_preflight_offline_within_grace_period_warns_and_passes():
    import datetime as dt

    from aia.auth.preflight import run_preflight

    past = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(hours=1)).isoformat()
    offline_until = (dt.datetime.now(tz=dt.UTC) + dt.timedelta(days=7)).isoformat()
    token = {
        "access_token": "old",
        "expires_at": past,
        "refresh_token": "rt",
        "auth_kind": "community",
        "offline_allowed_until": offline_until,
    }

    tui = MagicMock()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.refresh.side_effect = NetworkError("down")

    console = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
    ):
        run_preflight(console, tui, _FAKE_APP_CFG)  # must not raise

    tui.show_info.assert_called_once()
    tui.show_error.assert_not_called()


def test_preflight_offline_expired_blocks():
    import datetime as dt

    import typer
    from rich.console import Console

    from aia.auth.preflight import run_preflight

    past = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(hours=1)).isoformat()
    offline_expired = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(days=1)).isoformat()
    token = {
        "access_token": "old",
        "expires_at": past,
        "refresh_token": "rt",
        "auth_kind": "community",
        "offline_allowed_until": offline_expired,
    }

    tui = MagicMock()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.refresh.side_effect = NetworkError("down")

    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
        pytest.raises(typer.Exit) as exc_info,
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    assert exc_info.value.exit_code == 1
    tui.show_error.assert_called_once()


def test_preflight_revocation_clears_token_and_blocks():
    import datetime as dt

    import typer
    from rich.console import Console

    from aia.auth.preflight import run_preflight

    past = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(hours=1)).isoformat()
    token = {
        "access_token": "old",
        "expires_at": past,
        "refresh_token": "rt",
        "auth_kind": "community",
    }

    tui = MagicMock()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.refresh.side_effect = RevocationError("revoked")

    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
        pytest.raises(typer.Exit) as exc_info,
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    assert exc_info.value.exit_code == 1
    mock_store.delete_token.assert_called_once()
    tui.show_error.assert_called_once()


def test_preflight_expired_no_refresh_token_shows_error():
    import datetime as dt

    import typer
    from rich.console import Console

    from aia.auth.preflight import run_preflight

    past = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(hours=1)).isoformat()
    token = {
        "access_token": "old",
        "expires_at": past,
        "refresh_token": None,
        "auth_kind": "enterprise",
    }

    tui = MagicMock()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token

    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        pytest.raises(typer.Exit),
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    tui.show_error.assert_called_once()


# ---------------------------------------------------------------------------
# Preflight unit tests — periodic status check (_run_status_check)
# ---------------------------------------------------------------------------


def _valid_token_status_due(**extra):
    """Return a not-yet-expired token with no last_status_check (check due)."""
    import datetime as dt

    future = (dt.datetime.now(tz=dt.UTC) + dt.timedelta(hours=1)).isoformat()
    return {"access_token": "tok", "expires_at": future, **extra}


def test_status_check_passes_active_account_and_updates_timestamp():
    from rich.console import Console

    from aia.auth.auth_client import AccountStatus
    from aia.auth.preflight import run_preflight

    token = _valid_token_status_due()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.status.return_value = AccountStatus(
        is_active=True, is_revoked=False, auth_kind="community"
    )

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    mock_client.status.assert_called_once_with("tok")
    mock_store.update_last_status_check.assert_called_once()
    tui.show_error.assert_not_called()


def test_status_check_revoked_account_deletes_token_and_blocks():
    import typer
    from rich.console import Console

    from aia.auth.auth_client import AccountStatus
    from aia.auth.preflight import run_preflight

    token = _valid_token_status_due()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.status.return_value = AccountStatus(
        is_active=False, is_revoked=True, auth_kind="community"
    )

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
        pytest.raises(typer.Exit) as exc_info,
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    assert exc_info.value.exit_code == 1
    mock_store.delete_token.assert_called_once()
    tui.show_error.assert_called_once()


def test_status_check_401_deletes_token_and_blocks():
    import typer
    from rich.console import Console

    from aia.auth.auth_client import RevocationError
    from aia.auth.preflight import run_preflight

    token = _valid_token_status_due()
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.status.side_effect = RevocationError("Token revoked")

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
        pytest.raises(typer.Exit) as exc_info,
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    assert exc_info.value.exit_code == 1
    mock_store.delete_token.assert_called_once()
    tui.show_error.assert_called_once()


def test_status_check_network_error_within_offline_window_proceeds():
    import datetime as dt

    from rich.console import Console

    from aia.auth.preflight import run_preflight

    offline_until = (dt.datetime.now(tz=dt.UTC) + dt.timedelta(days=7)).isoformat()
    token = _valid_token_status_due(offline_allowed_until=offline_until)
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.status.side_effect = NetworkError("down")

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)  # must not raise

    tui.show_info.assert_called_once()
    tui.show_error.assert_not_called()


def test_status_check_network_error_expired_offline_window_blocks():
    import datetime as dt

    import typer
    from rich.console import Console

    from aia.auth.preflight import run_preflight

    offline_expired = (dt.datetime.now(tz=dt.UTC) - dt.timedelta(days=1)).isoformat()
    token = _valid_token_status_due(offline_allowed_until=offline_expired)
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.status.side_effect = NetworkError("down")

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
        pytest.raises(typer.Exit) as exc_info,
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)

    assert exc_info.value.exit_code == 1
    tui.show_error.assert_called_once()


def test_status_check_network_error_no_offline_window_enterprise_proceeds():
    from rich.console import Console

    from aia.auth.preflight import run_preflight

    # Enterprise token: no offline_allowed_until
    token = _valid_token_status_due(auth_kind="enterprise")
    mock_store = MagicMock()
    mock_store.get_token.return_value = token
    mock_client = MagicMock()
    mock_client.status.side_effect = NetworkError("down")

    tui = MagicMock()
    with (
        patch("aia.auth.preflight.TokenStore", return_value=mock_store),
        patch("aia.auth.preflight.get_auth_client", return_value=mock_client),
    ):
        run_preflight(Console(), tui, _FAKE_APP_CFG)  # must not raise

    tui.show_error.assert_not_called()
    tui.show_info.assert_not_called()

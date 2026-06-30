# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import sys
from datetime import datetime, timedelta, timezone
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from aia.auth.auth_client import (
    ActivationError,
    NetworkError,
    RevocationError,
    STATUS_CHECK_INTERVAL_HOURS,
    get_auth_client,
)
from aia.auth.token_store import TokenStore, _parse_dt
from aia.config.app_config import AppConfig
from aia.log import get_logger
from aia.ui.colors import PRIMARY

try:
    from aia.ee.telemetry.emitter import TelemetryEmitter
except ImportError:  # ee package absent
    TelemetryEmitter = None  # type: ignore[assignment,misc]

_log = get_logger("auth.preflight")


def run_preflight(
    console: Console, tui, app_cfg: AppConfig, emitter: "Optional[TelemetryEmitter]" = None
) -> None:
    """
    Enforce authentication before any protected CLI command.

    Exits with code 1 if the user cannot be authenticated. Returns normally
    if the check passes so the caller can continue executing the command.
    """
    store = TokenStore(emitter=emitter)
    token = store.get_token(skip_expiry_check=True)

    if token is None:
        _log.debug("auth: no stored token — starting activation flow")
        _run_activation_flow(console, tui, store, app_cfg.signup_url, app_cfg.auth_base_url)
        return

    auth_kind = token.get("auth_kind", "community")

    # Fast path — access token is still valid.
    expires_at = token.get("expires_at")
    if expires_at:
        try:
            if datetime.now(timezone.utc) < _parse_dt(expires_at):
                _log.debug("auth: valid access token (auth_kind=%s)", auth_kind)
                if _status_check_due(token):
                    _run_status_check(store, token, tui, app_cfg)
                return
        except ValueError:
            _log.debug("auth: unparseable expires_at, treating as expired")

    # Access token is expired — attempt silent refresh.
    refresh_token_val = token.get("refresh_token")
    if refresh_token_val:
        client = get_auth_client(app_cfg.auth_base_url)
        try:
            result = client.refresh(refresh_token_val)
            store.store_token(
                access_token=result.access_token,
                refresh_token=result.refresh_token,
                auth_kind=result.auth_kind,
                access_expires_at=result.access_expires_at.isoformat(),
                offline_allowed_until=result.offline_allowed_until.isoformat(),
                user_id=result.user_id,
            )
            store.cache_jwks(result.access_token)
            _log.debug("auth: token refreshed (auth_kind=%s)", result.auth_kind)
            return

        except NetworkError:
            _log.warning("auth: refresh failed — backend unreachable, checking offline window")
            _check_offline_window(token, tui, app_cfg.signup_url)
            return  # offline window valid — caller proceeds with warning

        except RevocationError:
            _log.error("auth: token revoked by backend (auth_kind=%s)", auth_kind)
            store.delete_token()
            tui.show_error(
                "Account revoked",
                "Your account access has been revoked. Contact support for assistance.",
            )
            raise typer.Exit(1)

    # No usable refresh token.
    _log.warning("auth: no refresh token available (auth_kind=%s)", auth_kind)
    _show_reauth_message(tui, auth_kind, app_cfg.signup_url)
    raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _status_check_due(token: dict) -> bool:
    """Return True when the periodic revocation status check should run."""
    last_check = token.get("last_status_check")
    if last_check is None:
        return True
    try:
        threshold = _parse_dt(last_check) + timedelta(hours=STATUS_CHECK_INTERVAL_HOURS)
        return datetime.now(timezone.utc) >= threshold
    except ValueError:
        return True


def _run_status_check(store: "TokenStore", token: dict, tui, app_cfg: "AppConfig") -> None:
    """
    Call the backend status endpoint and enforce revocation.

    On NetworkError the offline grace window is checked — if still valid the
    caller proceeds normally; if expired ``typer.Exit(1)`` is raised.
    Revoked accounts have their token deleted and are exited immediately.
    """
    access_token = token.get("access_token", "")
    auth_kind = token.get("auth_kind", "community")
    client = get_auth_client(app_cfg.auth_base_url)
    try:
        status = client.status(access_token)
    except NetworkError:
        if token.get("offline_allowed_until"):
            _log.warning("auth: status check failed — backend unreachable, checking offline window")
            _check_offline_window(token, tui, app_cfg.signup_url)
        else:
            _log.warning(
                "auth: status check failed — backend unreachable, "
                "no offline window configured, proceeding on valid token (auth_kind=%s)",
                auth_kind,
            )
        return

    if status.is_revoked:
        _log.error("auth: account revoked by backend (auth_kind=%s)", auth_kind)
        store.delete_token()
        tui.show_error(
            "Account revoked",
            "Your account access has been revoked. Contact support for assistance.",
        )
        raise typer.Exit(1)

    store.update_last_status_check()
    _log.debug("auth: periodic status check passed (auth_kind=%s)", auth_kind)


def _check_offline_window(token: dict, tui, signup_url: str) -> None:
    """Raise ``typer.Exit(1)`` when the offline grace window has expired."""
    offline_until = token.get("offline_allowed_until")
    if offline_until:
        try:
            offline_expiry = _parse_dt(offline_until)
            if datetime.now(timezone.utc) < offline_expiry:
                _log.warning(
                    "auth: running offline, grace window valid until %s",
                    offline_expiry.strftime("%Y-%m-%d"),
                )
                tui.show_info(
                    f"Cannot reach auth server. "
                    f"Running offline (valid until {offline_expiry.strftime('%Y-%m-%d')}).",
                    title="Offline mode",
                )
                return
        except ValueError:
            _log.debug("auth: unparseable offline_allowed_until")

    auth_kind = token.get("auth_kind", "community")
    _log.error("auth: offline grace window expired (auth_kind=%s)", auth_kind)
    _show_reauth_message(tui, auth_kind, signup_url, reason="offline grace period has expired")
    raise typer.Exit(1)


def _show_reauth_message(
    tui, auth_kind: str, signup_url: str, reason: str = "session has expired"
) -> None:
    if auth_kind == "enterprise":
        tui.show_error(
            f"Authentication required ({reason})",
            "Run `aia login` to re-authenticate.",
        )
    else:
        tui.show_error(
            f"Authentication required ({reason})",
            f"Visit {signup_url} to reactivate your account.",
        )


def _run_activation_flow(
    console: Console, tui, store: TokenStore, signup_url: str, auth_base_url: str
) -> None:
    """Guide a new user through the community/business activation flow."""
    intro = Text(justify="center")
    intro.append("aia cli\n", style=f"bold {PRIMARY}")
    intro.append("An Intelligent AI Agent by Sofcase", style="white")
    console.print(Panel(intro, border_style=PRIMARY, padding=(0, 2), expand=False))
    console.print()

    console.print(
        f"Create a free account at the link below to get started:\n\n"
        f"  [{PRIMARY}]{signup_url}[/{PRIMARY}]\n\n"
        f"You will receive an activation token by email."
    )
    console.print()

    activation_token = _prompt_activation_token()
    console.print()

    client = get_auth_client(auth_base_url)
    try:
        with tui.show_progress("Activating...") as progress:
            progress.add_task("", total=None)
            result = client.activate(activation_token)
    except ActivationError as exc:
        _log.error("auth: activation failed — %s", exc)
        tui.show_error("Activation failed", str(exc))
        raise typer.Exit(1)
    except NetworkError as exc:
        _log.error("auth: cannot reach activation server — %s", exc)
        tui.show_error("Cannot reach activation server", str(exc))
        raise typer.Exit(1)

    store.store_token(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        auth_kind=result.auth_kind,
        access_expires_at=result.access_expires_at.isoformat(),
        offline_allowed_until=result.offline_allowed_until.isoformat(),
        user_id=result.user_id,
    )
    store.cache_jwks(result.access_token)
    _log.debug(
        "auth: activation successful (auth_kind=%s, user_id=%s)", result.auth_kind, result.user_id
    )
    tui.show_success("Activation confirmed. Welcome to AIA!")


def _prompt_activation_token() -> str:
    """
    Prompt for the activation token.

    Reads from /dev/tty when stdin is piped (e.g. ``echo "q" | aia chat``)
    so activation works even when the command was invoked with piped input.
    """
    prompt_text = "Paste activation token: "
    if not sys.stdin.isatty():
        try:
            with open("/dev/tty") as tty:
                sys.stderr.write(prompt_text)
                sys.stderr.flush()
                return tty.readline().strip()
        except OSError:
            pass
    return input(prompt_text).strip()

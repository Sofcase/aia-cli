# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.
# Licensed under the AIA Commercial & Enterprise License. See LICENSE_EE.md.
"""Login command implementation."""

import asyncio
from rich.console import Console
from aia.ee.auth.device_flow import DeviceFlowAuth
from aia.auth.token_store import TokenStore
from aia.config.defaults import OAUTH_DEVICE_AUTH_ENDPOINT, OAUTH_TOKEN_ENDPOINT
from aia.ee.telemetry import TelemetryEmitter, load_config as load_telemetry_config
from aia.ui.branding import render_logo
from aia.ui.headless_ui import ConsoleUI
from aia.ui.colors import PRIMARY


async def login_async(app_cfg):
    """Async login implementation."""
    console = Console()
    tui = ConsoleUI()
    emitter = TelemetryEmitter(config=load_telemetry_config())

    # Initialize auth
    auth = DeviceFlowAuth(
        client_id=app_cfg.oauth_client_id,
        device_authorization_endpoint=OAUTH_DEVICE_AUTH_ENDPOINT,
        token_endpoint=OAUTH_TOKEN_ENDPOINT,
    )

    try:
        # Start device flow
        with tui.show_progress("Initiating authentication...") as progress:
            progress.add_task("", total=None)
            device_code_response = await auth.start_device_flow()

        # Display user code
        console.print()
        console.print(
            f"[bold]Please visit:[/bold] [bold {PRIMARY}]{device_code_response.verification_uri}[/bold {PRIMARY}]"
        )
        console.print(
            f"[bold]And enter code:[/bold] [bold {PRIMARY}]{device_code_response.user_code}[/bold {PRIMARY}]"
        )
        console.print()

        # Open browser (optional)
        if device_code_response.verification_uri_complete:
            console.print(f"[dim]Or open: {device_code_response.verification_uri_complete}[/dim]")
            console.print()

        # Poll for token
        with tui.show_progress("Waiting for authorization...") as progress:
            progress.add_task("", total=None)
            token_response = await auth.poll_for_token(
                device_code_response.device_code, device_code_response.interval
            )

        # Store token
        token_store = TokenStore(emitter=emitter)
        token_store.store_token(
            access_token=token_response.access_token,
            token_type=token_response.token_type,
            expires_in=token_response.expires_in,
            refresh_token=token_response.refresh_token,
            auth_kind="enterprise",
        )

        tui.show_success("Successfully authenticated!")

    except TimeoutError:
        tui.show_error("Authentication timed out", "Please try again.")
    except Exception as e:
        tui.show_error("Authentication failed", str(e))


def login_command():
    """Handle login command."""
    from aia.config.app_config import build_app_config

    app_cfg = build_app_config()
    render_logo()
    asyncio.run(login_async(app_cfg))

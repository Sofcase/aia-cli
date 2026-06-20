# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.

import asyncio
import httpx
import time
from typing import Optional
from dataclasses import dataclass


@dataclass
class DeviceCodeResponse:
    """Response from device authorization request."""

    device_code: str
    user_code: str
    verification_uri: str
    verification_uri_complete: Optional[str]
    expires_in: int
    interval: int


@dataclass
class TokenResponse:
    """Response from token request."""

    access_token: str
    token_type: str
    expires_in: int
    refresh_token: Optional[str] = None
    scope: Optional[str] = None


class DeviceFlowAuth:
    """
    OAuth 2.0 Device Authorization Flow implementation.

    This implements the device flow for CLI applications as specified in RFC 8628.
    """

    def __init__(
        self,
        client_id: str,
        device_authorization_endpoint: str,
        token_endpoint: str,
        scope: Optional[str] = None,
    ):
        self.client_id = client_id
        self.device_authorization_endpoint = device_authorization_endpoint
        self.token_endpoint = token_endpoint
        self.scope = scope

    async def start_device_flow(self) -> DeviceCodeResponse:
        """
        Initiate the device authorization flow.

        Returns:
            DeviceCodeResponse with user code and verification URL
        """
        async with httpx.AsyncClient() as client:
            data = {
                "client_id": self.client_id,
            }
            if self.scope:
                data["scope"] = self.scope

            response = await client.post(self.device_authorization_endpoint, data=data)
            response.raise_for_status()

            result = response.json()
            return DeviceCodeResponse(
                device_code=result["device_code"],
                user_code=result["user_code"],
                verification_uri=result["verification_uri"],
                verification_uri_complete=result.get("verification_uri_complete"),
                expires_in=result["expires_in"],
                interval=result.get("interval", 5),
            )

    async def poll_for_token(
        self, device_code: str, interval: int, timeout: int = 300
    ) -> TokenResponse:
        """
        Poll for access token after user authorization.

        Args:
            device_code: Device code from start_device_flow
            interval: Polling interval in seconds
            timeout: Maximum time to wait in seconds

        Returns:
            TokenResponse with access token

        Raises:
            TimeoutError: If user doesn't authorize within timeout
            httpx.HTTPError: If authorization fails
        """
        start_time = time.time()

        async with httpx.AsyncClient() as client:
            while True:
                if time.time() - start_time > timeout:
                    raise TimeoutError("Device authorization timed out")

                data = {
                    "client_id": self.client_id,
                    "device_code": device_code,
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                }

                response = await client.post(self.token_endpoint, data=data)

                if response.status_code == 200:
                    result = response.json()
                    return TokenResponse(
                        access_token=result["access_token"],
                        token_type=result["token_type"],
                        expires_in=result["expires_in"],
                        refresh_token=result.get("refresh_token"),
                        scope=result.get("scope"),
                    )

                result = response.json()
                error = result.get("error")

                if error == "authorization_pending":
                    # User hasn't authorized yet, keep polling
                    await asyncio.sleep(interval)
                    continue
                elif error == "slow_down":
                    # We're polling too fast, increase interval
                    interval += 5
                    await asyncio.sleep(interval)
                    continue
                elif error in ("access_denied", "expired_token"):
                    # User denied or token expired
                    raise httpx.HTTPError(f"Authorization failed: {error}")
                else:
                    # Unknown error
                    response.raise_for_status()

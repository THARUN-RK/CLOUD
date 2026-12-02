"""Render-native self-healing provider using the Render REST API.

Calls POST https://api.render.com/v1/services/{serviceId}/restart
and verifies recovery by polling the service's /health endpoint.
RENDER_API_KEY is read from server config and NEVER returned in logs, responses, or errors.
"""

from __future__ import annotations

import time
import httpx

from app.core.config import get_settings


class RenderProviderError(RuntimeError):
    """Raised when the Render API restart or health verification fails."""


class RenderApiProvider:
    """Executes allowlisted service restarts via the Render REST API."""

    BASE_URL = "https://api.render.com/v1"

    def __init__(
        self,
        api_key: str | None = None,
        api_transport: httpx.BaseTransport | None = None,
        health_transport: httpx.BaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = (api_key if api_key is not None else settings.RENDER_API_KEY).strip()
        self._api_transport = api_transport
        self._health_transport = health_transport

    def restart_service(self, service_id: str) -> None:
        """Trigger a Render service restart via POST /v1/services/{serviceId}/restart."""
        if not self._api_key:
            raise RenderProviderError("RENDER_API_KEY is not configured on the backend")

        with httpx.Client(base_url=self.BASE_URL, timeout=15.0, transport=self._api_transport) as client:
            resp = client.post(
                f"/services/{service_id}/restart",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Accept": "application/json",
                },
            )
            if resp.status_code not in (200, 202, 204):
                raise RenderProviderError(
                    f"Render API restart rejected for '{service_id}': HTTP {resp.status_code}"
                )

    def verify_service_healthy(
        self,
        health_url: str | None,
        timeout_seconds: float = 30.0,
        poll_interval_seconds: float = 1.0,
    ) -> tuple[bool, str]:
        """Poll the service /health endpoint until 2xx or timeout."""
        if not health_url:
            return True, "Restart accepted by Render API (no health_url configured for polling)"

        deadline = time.monotonic() + timeout_seconds
        last_err = "unknown"
        with httpx.Client(timeout=5.0, transport=self._health_transport) as client:
            while time.monotonic() <= deadline:
                try:
                    resp = client.get(health_url)
                    if 200 <= resp.status_code < 300:
                        return True, f"Service healthy at {health_url} (HTTP {resp.status_code})"
                    last_err = f"HTTP {resp.status_code}"
                except Exception as exc:
                    last_err = type(exc).__name__
                time.sleep(poll_interval_seconds)

        return False, f"Health verification timed out for {health_url} (last={last_err})"

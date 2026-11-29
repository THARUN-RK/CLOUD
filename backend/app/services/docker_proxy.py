"""Restricted Docker access wrapper via docker-socket-proxy.

Only permits container inspect and container restart over HTTP to DOCKER_PROXY_URL.
Never mounts or accesses the raw Docker socket or restarts host processes.
"""

from __future__ import annotations

from typing import Any
import httpx

from app.core.config import get_settings


class DockerProxyError(RuntimeError):
    """Raised when the restricted Docker proxy is unavailable or rejects an operation."""


class DockerProxyClient:
    """HTTP client for tecnativa/docker-socket-proxy (containers restart/inspect only)."""

    def __init__(self, base_url: str | None = None, transport: httpx.BaseTransport | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url if base_url is not None else settings.DOCKER_PROXY_URL).rstrip("/")
        self._transport = transport

    def _client(self) -> httpx.Client:
        if not self.base_url:
            raise DockerProxyError("DOCKER_PROXY_URL is not configured")
        return httpx.Client(base_url=self.base_url, timeout=15.0, transport=self._transport)

    def inspect_container(self, container_name: str) -> dict[str, Any]:
        """Inspect container state via GET /containers/{name}/json."""
        with self._client() as client:
            resp = client.get(f"/containers/{container_name}/json")
            if resp.status_code != 200:
                raise DockerProxyError(
                    f"Docker proxy inspect failed for '{container_name}': HTTP {resp.status_code}"
                )
            return resp.json()

    def restart_container(self, container_name: str, timeout_seconds: int = 10) -> None:
        """Restart an allowlisted container via POST /containers/{name}/restart."""
        with self._client() as client:
            resp = client.post(
                f"/containers/{container_name}/restart",
                params={"t": timeout_seconds},
            )
            if resp.status_code not in (200, 204):
                raise DockerProxyError(
                    f"Docker proxy restart failed for '{container_name}': HTTP {resp.status_code}"
                )

    def verify_container_healthy(self, container_name: str) -> tuple[bool, str]:
        """Verify container is running and healthy (if Healthcheck is configured)."""
        data = self.inspect_container(container_name)
        state = data.get("State", {})
        running = bool(state.get("Running", False))
        health_status = state.get("Health", {}).get("Status")
        if not running:
            return False, f"Container '{container_name}' is not running (status={state.get('Status')})"
        if health_status and health_status != "healthy":
            return False, f"Container '{container_name}' health is '{health_status}'"
        return True, f"Container '{container_name}' running and healthy"

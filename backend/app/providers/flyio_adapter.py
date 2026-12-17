"""Fly.io Machines API adapter."""

from __future__ import annotations

from typing import Any
import httpx

from app.providers.base import (
    CloudProviderAdapter,
    DiscoveredResource,
    IntegrationCheckResult,
    ProviderCapabilities,
    ProviderMetricResult,
    RestartResult,
)


class FlyIOAdapter(CloudProviderAdapter):
    BASE_URL = "https://api.machines.dev/v1"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="flyio",
            display_name="Fly.io",
            category="app_hosting",
            supports_discovery=True,
            supports_metrics=False,
            supports_restart=True,
            auth_methods=["api_token"],
            least_privilege_permissions=["Fly.io Deploy/Org Token (apps:read, machines:restart)"],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        token = str(credentials.get("api_token") or "").strip()
        org_slug = str(credentials.get("org_slug") or "personal").strip()
        if not token:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="Missing Fly.io API token")
        try:
            with httpx.Client(base_url=self.BASE_URL, timeout=10.0) as client:
                resp = client.get("/apps", params={"org_slug": org_slug}, headers={"Authorization": f"Bearer {token}"})
                if resp.status_code == 200:
                    return IntegrationCheckResult(status="CONNECTED", message="Fly.io API token verified", permissions_checked=["apps:read"])
                return IntegrationCheckResult(status="ERROR", message=f"Fly.io API returned HTTP {resp.status_code}")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"Fly.io API unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        token = str(credentials.get("api_token") or "").strip()
        org_slug = str(credentials.get("org_slug") or "personal").strip()
        if not token:
            return []
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.get("/apps", params={"org_slug": org_slug}, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 200:
                return []
            apps = resp.json().get("apps", [])
        return [
            DiscoveredResource(
                resource_id=str(a.get("name", "")),
                name=str(a.get("name", "fly-app")),
                platform="firecracker_vm",
                health_url=f"https://{a['name']}.fly.dev/health" if a.get("name") else None,
                status="active",
            )
            for a in apps
        ]

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Use embedded CloudSentry agent or external /health probe for Fly.io metrics.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token or "/" not in resource_id:
            return RestartResult(supported=True, success=False, message="Fly.io restart requires '<app_name>/<machine_id>' and API token")
        app_name, machine_id = resource_id.split("/", 1)
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.post(f"/apps/{app_name}/machines/{machine_id}/restart", headers={"Authorization": f"Bearer {token}"})
            if resp.status_code in (200, 202, 204):
                return RestartResult(supported=True, success=True, message=f"Fly.io machine {machine_id} restart accepted")
            return RestartResult(supported=True, success=False, message=f"Fly.io restart failed: HTTP {resp.status_code}")

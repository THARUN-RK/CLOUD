"""DigitalOcean Droplets & App Platform adapter (API token)."""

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


class DigitalOceanAdapter(CloudProviderAdapter):
    BASE_URL = "https://api.digitalocean.com/v2"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="digitalocean",
            display_name="DigitalOcean",
            category="app_hosting",
            supports_discovery=True,
            supports_metrics=False,
            supports_restart=True,
            auth_methods=["api_token"],
            least_privilege_permissions=["DigitalOcean Scoped Token (droplet:read, droplet:action, app:read)"],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="Missing DigitalOcean API token")
        try:
            with httpx.Client(base_url=self.BASE_URL, timeout=10.0) as client:
                resp = client.get("/account", headers={"Authorization": f"Bearer {token}"})
                if resp.status_code == 200:
                    return IntegrationCheckResult(status="CONNECTED", message="DigitalOcean API token verified", permissions_checked=["account:read"])
                return IntegrationCheckResult(status="ERROR", message=f"DigitalOcean API returned HTTP {resp.status_code}")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"DigitalOcean API unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return []
        resources: list[DiscoveredResource] = []
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.get("/droplets", params={"per_page": 20}, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code == 200:
                for d in resp.json().get("droplets", []):
                    resources.append(
                        DiscoveredResource(
                            resource_id=str(d.get("id", "")),
                            name=str(d.get("name", "droplet")),
                            platform="droplet_vm",
                            region=d.get("region", {}).get("slug"),
                            status=str(d.get("status", "active")),
                        )
                    )
        return resources

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Install CloudSentry Linux/Docker agent on DigitalOcean Droplet for CPU/RAM/Disk metrics.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return RestartResult(supported=True, success=False, message="Missing DigitalOcean API token")
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.post(
                f"/droplets/{resource_id}/actions",
                json={"type": "reboot"},
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code in (200, 201, 202):
                return RestartResult(supported=True, success=True, message=f"DigitalOcean droplet {resource_id} reboot accepted")
            return RestartResult(supported=True, success=False, message=f"DigitalOcean reboot failed: HTTP {resp.status_code}")

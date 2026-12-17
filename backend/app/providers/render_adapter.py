"""Render cloud hosting adapter using the Render REST API v1."""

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


class RenderAdapter(CloudProviderAdapter):
    BASE_URL = "https://api.render.com/v1"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="render",
            display_name="Render",
            category="app_hosting",
            supports_discovery=True,
            supports_metrics=False,
            supports_restart=True,
            auth_methods=["api_token"],
            least_privilege_permissions=["Render API Key (services:read, services:restart)"],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="Missing Render API token")
        try:
            with httpx.Client(base_url=self.BASE_URL, timeout=10.0) as client:
                resp = client.get("/services", params={"limit": 1}, headers={"Authorization": f"Bearer {token}"})
                if resp.status_code == 200:
                    return IntegrationCheckResult(
                        status="CONNECTED",
                        message="Render API token verified",
                        permissions_checked=["services:read"],
                    )
                if resp.status_code in (401, 403):
                    return IntegrationCheckResult(status="ERROR", message="Render API token rejected (401/403)")
                return IntegrationCheckResult(status="ERROR", message=f"Render API returned HTTP {resp.status_code}")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"Render API unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return []
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.get("/services", params={"limit": 20}, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 200:
                return []
            items = resp.json()
        resources: list[DiscoveredResource] = []
        for entry in items:
            svc = entry.get("service", entry)
            details = svc.get("serviceDetails", {})
            url = details.get("url")
            resources.append(
                DiscoveredResource(
                    resource_id=str(svc.get("id", "")),
                    name=str(svc.get("name", "render-service")),
                    platform=str(svc.get("type", "web_service")),
                    region=details.get("region"),
                    health_url=f"{url.rstrip('/')}/health" if url else None,
                    status="suspended" if svc.get("suspended") == "suspended" else "active",
                )
            )
        return resources

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Render REST API does not expose CPU/RAM time-series on Free tier; use embedded agent or external /health probe.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return RestartResult(supported=True, success=False, message="Missing Render API token")
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.post(
                f"/services/{resource_id}/restart",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            if resp.status_code in (200, 202, 204):
                return RestartResult(supported=True, success=True, message=f"Render restart accepted for {resource_id}")
            return RestartResult(
                supported=True,
                success=False,
                message=f"Render API restart failed: HTTP {resp.status_code}",
            )

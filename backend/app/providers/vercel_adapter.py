"""Vercel serverless hosting adapter (API token)."""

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


class VercelAdapter(CloudProviderAdapter):
    BASE_URL = "https://api.vercel.com"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="vercel",
            display_name="Vercel",
            category="app_hosting",
            supports_discovery=True,
            supports_metrics=False,
            supports_restart=False,
            auth_methods=["api_token"],
            least_privilege_permissions=["Vercel Read-Only Token (projects:read, deployments:read)"],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="Missing Vercel API token")
        try:
            with httpx.Client(base_url=self.BASE_URL, timeout=10.0) as client:
                resp = client.get("/v9/projects", params={"limit": 1}, headers={"Authorization": f"Bearer {token}"})
                if resp.status_code == 200:
                    return IntegrationCheckResult(status="CONNECTED", message="Vercel API token verified", permissions_checked=["projects:read"])
                return IntegrationCheckResult(status="ERROR", message=f"Vercel API returned HTTP {resp.status_code}")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"Vercel API unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return []
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.get("/v9/projects", params={"limit": 20}, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 200:
                return []
            projects = resp.json().get("projects", [])
        return [
            DiscoveredResource(
                resource_id=str(p.get("id", "")),
                name=str(p.get("name", "vercel-project")),
                platform="serverless",
                health_url=f"https://{p['name']}.vercel.app" if p.get("name") else None,
                status="active",
            )
            for p in projects
        ]

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Vercel serverless does not expose host CPU/RAM; use agentless /health probing.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        return RestartResult(
            supported=False,
            success=False,
            message="Restart is unsupported on Vercel serverless deployments.",
        )

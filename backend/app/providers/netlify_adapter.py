"""Netlify static/serverless hosting adapter (API token)."""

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


class NetlifyAdapter(CloudProviderAdapter):
    BASE_URL = "https://api.netlify.com/api/v1"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="netlify",
            display_name="Netlify",
            category="app_hosting",
            supports_discovery=True,
            supports_metrics=False,
            supports_restart=False,
            auth_methods=["api_token"],
            least_privilege_permissions=["Netlify Personal Access Token (sites:read)"],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="Missing Netlify API token")
        try:
            with httpx.Client(base_url=self.BASE_URL, timeout=10.0) as client:
                resp = client.get("/sites", params={"per_page": 1}, headers={"Authorization": f"Bearer {token}"})
                if resp.status_code == 200:
                    return IntegrationCheckResult(status="CONNECTED", message="Netlify API token verified", permissions_checked=["sites:read"])
                return IntegrationCheckResult(status="ERROR", message=f"Netlify API returned HTTP {resp.status_code}")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"Netlify API unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return []
        with httpx.Client(base_url=self.BASE_URL, timeout=15.0) as client:
            resp = client.get("/sites", params={"per_page": 20}, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 200:
                return []
            sites = resp.json()
        return [
            DiscoveredResource(
                resource_id=str(s.get("id", "")),
                name=str(s.get("name", "netlify-site")),
                platform="serverless",
                health_url=s.get("ssl_url") or s.get("url"),
                status="active",
            )
            for s in sites
        ]

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Netlify does not expose host CPU/RAM; use agentless /health probing.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        return RestartResult(
            supported=False,
            success=False,
            message="Restart is unsupported on Netlify static/serverless sites.",
        )

"""Railway hosting adapter (GraphQL API token)."""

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


class RailwayAdapter(CloudProviderAdapter):
    ENDPOINT = "https://backboard.railway.app/graphql/v2"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="railway",
            display_name="Railway",
            category="app_hosting",
            supports_discovery=True,
            supports_metrics=False,
            supports_restart=True,
            auth_methods=["api_token"],
            least_privilege_permissions=["Railway Project/Account API Token (projects:read, deployment:restart)"],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="Missing Railway API token")
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    self.ENDPOINT,
                    json={"query": "query { me { id email } }"},
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code == 200 and not resp.json().get("errors"):
                    return IntegrationCheckResult(status="CONNECTED", message="Railway API token verified", permissions_checked=["me:read"])
                return IntegrationCheckResult(status="ERROR", message=f"Railway API rejected token (HTTP {resp.status_code})")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"Railway API unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        token = str(credentials.get("api_token") or "").strip()
        if not token:
            return []
        query = "query { projects { edges { node { id name services { edges { node { id name } } } } } } }"
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(self.ENDPOINT, json={"query": query}, headers={"Authorization": f"Bearer {token}"})
            if resp.status_code != 200:
                return []
            edges = resp.json().get("data", {}).get("projects", {}).get("edges", [])
        resources: list[DiscoveredResource] = []
        for edge in edges:
            proj = edge.get("node", {})
            for svc_edge in proj.get("services", {}).get("edges", []):
                svc = svc_edge.get("node", {})
                resources.append(
                    DiscoveredResource(
                        resource_id=str(svc.get("id", "")),
                        name=f"{proj.get('name', 'proj')}/{svc.get('name', 'svc')}",
                        platform="container",
                        status="active",
                    )
                )
        return resources

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Use embedded CloudSentry agent inside Railway service for CPU/RAM metrics.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        return RestartResult(
            supported=True,
            success=False,
            message="Railway deploymentRestart requires environmentId + deploymentId.",
        )

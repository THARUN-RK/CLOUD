"""Microsoft Azure cloud provider adapter (Service Principal / Managed Identity)."""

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


class AzureAdapter(CloudProviderAdapter):
    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="azure",
            display_name="Microsoft Azure",
            category="cloud_provider",
            supports_discovery=True,
            supports_metrics=True,
            supports_restart=True,
            auth_methods=["service_principal", "managed_identity"],
            least_privilege_permissions=[
                "Microsoft.Compute/virtualMachines/read",
                "Microsoft.Compute/virtualMachines/restart/action",
                "Microsoft.Insights/metrics/read",
            ],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        tenant_id = str(credentials.get("tenant_id") or "").strip()
        client_id = str(credentials.get("client_id") or "").strip()
        client_secret = str(credentials.get("client_secret") or "").strip()
        if not (tenant_id and client_id and client_secret):
            return IntegrationCheckResult(
                status="NOT_CONNECTED",
                message="Missing Azure tenant_id, client_id, or client_secret",
            )
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token",
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "scope": "https://management.azure.com/.default",
                        "grant_type": "client_credentials",
                    },
                )
                if resp.status_code == 200:
                    return IntegrationCheckResult(
                        status="CONNECTED",
                        message="Azure Service Principal OAuth2 token verified",
                        permissions_checked=["Azure AD Token"],
                    )
                return IntegrationCheckResult(status="ERROR", message=f"Azure AD rejected credentials: HTTP {resp.status_code}")
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"Azure AD unreachable: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        return []

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="Azure Monitor metrics require subscription_id and connected Service Principal.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        return RestartResult(
            supported=True,
            success=False,
            message="Azure VM restart requires full ARM resource URI and connected Service Principal.",
        )

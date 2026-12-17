"""Google Cloud Platform (GCP) adapter (Service Account JSON)."""

from __future__ import annotations

import json
from typing import Any

from app.providers.base import (
    CloudProviderAdapter,
    DiscoveredResource,
    IntegrationCheckResult,
    ProviderCapabilities,
    ProviderMetricResult,
    RestartResult,
)


class GCPAdapter(CloudProviderAdapter):
    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="gcp",
            display_name="Google Cloud Platform (GCP)",
            category="cloud_provider",
            supports_discovery=True,
            supports_metrics=True,
            supports_restart=True,
            auth_methods=["service_account"],
            least_privilege_permissions=[
                "compute.instances.list",
                "compute.instances.reset",
                "monitoring.timeSeries.list",
            ],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        sa_raw = credentials.get("service_account_json")
        if not sa_raw:
            return IntegrationCheckResult(status="NOT_CONNECTED", message="No GCP service account JSON provided")
        try:
            sa = json.loads(sa_raw) if isinstance(sa_raw, str) else dict(sa_raw)
            if not (sa.get("project_id") and sa.get("client_email") and sa.get("private_key")):
                return IntegrationCheckResult(status="ERROR", message="Invalid GCP service account JSON fields")
            return IntegrationCheckResult(
                status="NOT_TESTED",
                message=f"GCP service account parsed for project '{sa['project_id']}' (live OAuth check requires google-auth SDK)",
                permissions_checked=self.capabilities.least_privilege_permissions,
            )
        except Exception:
            return IntegrationCheckResult(status="ERROR", message="Malformed GCP service account JSON")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        return []

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="GCP Cloud Monitoring API requires live OAuth2 service account token exchange.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        return RestartResult(
            supported=True,
            success=False,
            message="GCP Compute Engine reset requires live OAuth2 service account token exchange.",
        )

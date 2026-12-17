"""Multi-cloud provider adapter interfaces and shared result types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ProviderCapabilities:
    provider: str
    display_name: str
    category: str  # cloud_provider | app_hosting | infrastructure
    supports_discovery: bool
    supports_metrics: bool
    supports_restart: bool
    auth_methods: list[str]
    least_privilege_permissions: list[str]


@dataclass
class IntegrationCheckResult:
    status: str  # CONNECTED | NOT_CONNECTED | NOT_TESTED | ERROR
    message: str
    permissions_checked: list[str] = field(default_factory=list)


@dataclass
class DiscoveredResource:
    resource_id: str
    name: str
    platform: str
    region: str | None = None
    health_url: str | None = None
    status: str = "unknown"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderMetricResult:
    available: bool
    metrics: dict[str, float | None] = field(default_factory=dict)
    unavailable_reason: str | None = None


@dataclass
class RestartResult:
    supported: bool
    success: bool
    message: str


class CloudProviderAdapter(ABC):
    """Provider-independent interface for all cloud and hosting adapters."""

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Return supported capabilities, auth methods, and least-privilege permissions."""

    @abstractmethod
    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        """Validate provider credentials without ever logging secrets."""

    @abstractmethod
    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        """Discover applications, VMs, or services in the connected account."""

    @abstractmethod
    def fetch_provider_metrics(
        self, credentials: dict[str, Any], resource_id: str
    ) -> ProviderMetricResult:
        """Fetch provider-specific metrics where supported; clearly mark unavailable metrics."""

    @abstractmethod
    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        """Restart an allowlisted workload if supported by the provider."""

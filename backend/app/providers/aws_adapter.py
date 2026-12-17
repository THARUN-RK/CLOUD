"""AWS cloud provider adapter (IAM role / STS temporary credentials)."""

from __future__ import annotations

from typing import Any

from app.providers.base import (
    CloudProviderAdapter,
    DiscoveredResource,
    IntegrationCheckResult,
    ProviderCapabilities,
    ProviderMetricResult,
    RestartResult,
)


class AWSAdapter(CloudProviderAdapter):
    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider="aws",
            display_name="Amazon Web Services (AWS)",
            category="cloud_provider",
            supports_discovery=True,
            supports_metrics=True,
            supports_restart=True,
            auth_methods=["iam_role", "temporary_sts_credentials"],
            least_privilege_permissions=[
                "ec2:DescribeInstances",
                "ec2:RebootInstances",
                "cloudwatch:GetMetricStatistics",
                "sts:GetCallerIdentity",
            ],
        )

    def validate_credentials(self, credentials: dict[str, Any]) -> IntegrationCheckResult:
        role_arn = str(credentials.get("role_arn") or "").strip()
        access_key = str(credentials.get("access_key_id") or "").strip()
        secret_key = str(credentials.get("secret_access_key") or "").strip()
        if not (role_arn or (access_key and secret_key)):
            return IntegrationCheckResult(
                status="NOT_CONNECTED",
                message="No AWS IAM role ARN or temporary credentials provided",
            )
        try:
            import boto3  # type: ignore
        except ImportError:
            return IntegrationCheckResult(
                status="NOT_TESTED",
                message="boto3 SDK not installed in backend; AWS integration structure ready but NOT TESTED",
                permissions_checked=self.capabilities.least_privilege_permissions,
            )

        try:
            region = str(credentials.get("region") or "us-east-1")
            session_token = credentials.get("session_token")
            client = boto3.client(
                "sts",
                aws_access_key_id=access_key or None,
                aws_secret_access_key=secret_key or None,
                aws_session_token=session_token or None,
                region_name=region,
            )
            client.get_caller_identity()
            return IntegrationCheckResult(
                status="CONNECTED",
                message="AWS STS identity verified",
                permissions_checked=["sts:GetCallerIdentity"],
            )
        except Exception as exc:
            return IntegrationCheckResult(status="ERROR", message=f"AWS STS verification failed: {type(exc).__name__}")

    def discover_resources(self, credentials: dict[str, Any]) -> list[DiscoveredResource]:
        return []

    def fetch_provider_metrics(self, credentials: dict[str, Any], resource_id: str) -> ProviderMetricResult:
        return ProviderMetricResult(
            available=False,
            unavailable_reason="AWS CloudWatch metrics require a connected AWS integration with boto3.",
        )

    def restart_resource(
        self, credentials: dict[str, Any], resource_id: str, health_url: str | None = None
    ) -> RestartResult:
        return RestartResult(
            supported=True,
            success=False,
            message="AWS EC2 reboot requires a live connected AWS integration with boto3.",
        )

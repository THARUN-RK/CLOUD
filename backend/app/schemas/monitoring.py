"""Pydantic v2 schemas for universal multi-cloud nodes and telemetry metrics."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import validate_external_url

NodeType = Literal["RENDER_API", "RENDER_SERVICE", "EXTERNAL_CLOUD", "AWS", "VM", "CONTAINER", "KUBERNETES", "SERVERLESS"]


class NodeRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    hostname: str = Field(min_length=1, max_length=255)
    ip_address: str | None = Field(default=None, max_length=64)
    environment: Literal["local", "aws", "render", "external", "production", "staging", "dev"] = "render"
    cloud_provider: str = Field(default="render", max_length=32)
    platform: str = Field(default="web_service", max_length=64)
    application_name: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=64)
    monitoring_method: Literal["agentless", "agent", "both"] = "both"
    integration_id: uuid.UUID | None = None
    external_resource_id: str | None = Field(default=None, max_length=128)
    node_type: NodeType = "RENDER_SERVICE"
    service_url: str | None = Field(default=None, max_length=512)
    health_url: str | None = Field(default=None, max_length=512)
    render_service_id: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=1000)
    probe_interval_seconds: int = Field(default=30, ge=5, le=3600)
    is_simulated: bool = False
    os_info: str | None = Field(default=None, max_length=255)
    cpu_cores: int | None = Field(default=None, ge=1)
    memory_total_mb: float | None = Field(default=None, gt=0)
    disk_total_gb: float | None = Field(default=None, gt=0)

    @field_validator("service_url", "health_url")
    @classmethod
    def _validate_urls(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return validate_external_url(v)


class NodeUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    hostname: str | None = Field(default=None, min_length=1, max_length=255)
    environment: Literal["local", "aws", "render", "external", "production", "staging", "dev"] | None = None
    cloud_provider: str | None = Field(default=None, max_length=32)
    platform: str | None = Field(default=None, max_length=64)
    application_name: str | None = Field(default=None, max_length=120)
    monitoring_method: Literal["agentless", "agent", "both"] | None = None
    service_url: str | None = Field(default=None, max_length=512)
    health_url: str | None = Field(default=None, max_length=512)
    render_service_id: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=1000)
    probe_interval_seconds: int | None = Field(default=None, ge=5, le=3600)

    @field_validator("service_url", "health_url")
    @classmethod
    def _validate_urls(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return validate_external_url(v)


class NodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    hostname: str
    ip_address: str | None
    environment: str
    cloud_provider: str
    platform: str
    application_name: str | None
    region: str | None
    monitoring_method: str
    integration_id: uuid.UUID | None
    external_resource_id: str | None
    node_type: str
    service_url: str | None
    health_url: str | None
    render_service_id: str | None
    description: str | None
    is_paused: bool
    owner_id: uuid.UUID | None
    probe_interval_seconds: int
    probe_status: str
    app_state: str
    telemetry_status: str
    last_probe_at: datetime | None
    last_success_probe_at: datetime | None
    last_failure_probe_at: datetime | None
    last_telemetry_at: datetime | None
    consecutive_failures: int
    ssl_expiry_days: float | None
    dns_resolved: bool | None
    uptime_percent: float | None
    is_simulated: bool
    status: str
    os_info: str | None
    cpu_cores: int | None
    memory_total_mb: float | None
    disk_total_gb: float | None
    last_seen_at: datetime | None
    created_at: datetime


class NodeRegisterResponse(BaseModel):
    node: NodeOut
    api_key: str


class MetricIngestRequest(BaseModel):
    cpu_percent: float = Field(ge=0.0, le=100.0, default=0.0)
    memory_percent: float = Field(ge=0.0, le=100.0, default=0.0)
    disk_percent: float = Field(ge=0.0, le=100.0, default=0.0)
    net_rx_bytes: float = Field(ge=0.0, default=0.0)
    net_tx_bytes: float = Field(ge=0.0, default=0.0)
    uptime_seconds: float = Field(ge=0.0, default=0.0)
    app_latency_ms: float | None = Field(default=None, ge=0.0)
    error_rate: float = Field(ge=0.0, le=100.0, default=0.0)
    request_count: int = Field(ge=0, default=0)
    http_status: int | None = None
    ssl_expiry_days: float | None = None
    dns_ok: bool | None = None
    availability: float | None = None
    metric_availability: dict[str, bool] | None = None
    source: str = Field(default="container_agent", max_length=32)
    container_restarts: int = Field(ge=0, default=0)
    container_health: dict[str, Any] | None = None
    is_simulated: bool = False
    recorded_at: datetime | None = None


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    node_id: uuid.UUID
    cpu_percent: float
    memory_percent: float
    disk_percent: float
    net_rx_bytes: float
    net_tx_bytes: float
    uptime_seconds: float
    app_latency_ms: float | None
    error_rate: float
    request_count: int
    http_status: int | None
    ssl_expiry_days: float | None
    dns_ok: bool | None
    availability: float | None
    metric_availability: dict[str, bool] | None
    source: str
    container_restarts: int
    container_health: dict[str, Any] | None
    is_simulated: bool
    recorded_at: datetime
    created_at: datetime

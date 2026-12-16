"""Pydantic v2 schemas for nodes and telemetry metrics (All-Render)."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

NodeType = Literal["RENDER_API", "RENDER_SERVICE", "EXTERNAL_CLOUD", "AWS"]


class NodeRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    hostname: str = Field(min_length=1, max_length=255)
    ip_address: str | None = Field(default=None, max_length=64)
    environment: Literal["local", "aws", "render", "external"] = "render"
    node_type: NodeType = "RENDER_SERVICE"
    health_url: str | None = Field(default=None, max_length=512)
    render_service_id: str | None = Field(default=None, max_length=128)
    is_simulated: bool = False
    os_info: str | None = Field(default=None, max_length=255)
    cpu_cores: int | None = Field(default=None, ge=1)
    memory_total_mb: float | None = Field(default=None, gt=0)
    disk_total_gb: float | None = Field(default=None, gt=0)


class NodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    hostname: str
    ip_address: str | None
    environment: str
    node_type: str
    health_url: str | None
    render_service_id: str | None
    probe_status: str
    last_probe_at: datetime | None
    consecutive_failures: int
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
    cpu_percent: float = Field(ge=0.0, le=100.0)
    memory_percent: float = Field(ge=0.0, le=100.0)
    disk_percent: float = Field(ge=0.0, le=100.0, default=0.0)
    net_rx_bytes: float = Field(ge=0.0, default=0.0)
    net_tx_bytes: float = Field(ge=0.0, default=0.0)
    uptime_seconds: float = Field(ge=0.0, default=0.0)
    app_latency_ms: float | None = Field(default=None, ge=0.0)
    error_rate: float = Field(ge=0.0, le=100.0, default=0.0)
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
    source: str
    container_restarts: int
    container_health: dict[str, Any] | None
    is_simulated: bool
    recorded_at: datetime
    created_at: datetime

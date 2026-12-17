"""Monitored node model (Render, cloud, VM, container)."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.db.base import Base, TimestampMixin


class Node(TimestampMixin, Base):
    __tablename__ = "nodes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    environment: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    cloud_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="render")
    platform: Mapped[str] = mapped_column(String(64), nullable=False, default="web_service")
    application_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    monitoring_method: Mapped[str] = mapped_column(String(32), nullable=False, default="both")
    integration_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cloud_integrations.id", ondelete="SET NULL"), nullable=True
    )
    external_resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    node_type: Mapped[str] = mapped_column(String(32), nullable=False, default="RENDER_SERVICE")
    service_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    health_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    render_service_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    probe_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    probe_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    last_probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure_probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_telemetry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ssl_expiry_days: Mapped[float | None] = mapped_column(Float, nullable=True)
    dns_resolved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    uptime_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    api_key_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="online")
    os_info: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cpu_cores: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memory_total_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    disk_total_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    metrics = relationship("Metric", back_populates="node", cascade="all, delete-orphan")
    anomalies = relationship("AnomalyEvent", back_populates="node", cascade="all, delete-orphan")
    incidents = relationship("Incident", back_populates="node", cascade="all, delete-orphan")

    @property
    def app_state(self) -> str:
        """Normalized service status: HEALTHY, DEGRADED, UNHEALTHY, OFFLINE, SLEEPING / COLD_START, UNKNOWN."""
        if self.is_paused:
            return "UNKNOWN"
        mapping = {
            "HEALTHY": "HEALTHY",
            "ONLINE": "HEALTHY",
            "DEGRADED": "DEGRADED",
            "UNHEALTHY": "UNHEALTHY",
            "UNREACHABLE": "OFFLINE",
            "OFFLINE": "OFFLINE",
            "SLEEPING/COLD_START": "SLEEPING / COLD_START",
            "UNKNOWN": "UNKNOWN",
        }
        if self.last_probe_at is None and self.last_telemetry_at is None:
            return "UNKNOWN"
        return mapping.get(self.probe_status, "UNKNOWN")

    @property
    def telemetry_status(self) -> str:
        """Internal agent telemetry state: ACTIVE, STALE, or NOT_INSTALLED."""
        if self.last_telemetry_at is None:
            return "NOT_INSTALLED"
        dt = self.last_telemetry_at
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - dt).total_seconds()
        stale_limit = get_settings().TELEMETRY_STALE_SECONDS
        return "STALE" if age > stale_limit else "ACTIVE"

    __table_args__ = (
        Index("ix_nodes_name", "name"),
        Index("ix_nodes_environment", "environment"),
        Index("ix_nodes_status", "status"),
    )

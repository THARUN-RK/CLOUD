"""Monitored node model (local or AWS)."""

from datetime import datetime
import uuid
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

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
    health_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    render_service_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    probe_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    probe_status: Mapped[str] = mapped_column(String(32), nullable=False, default="HEALTHY")
    last_probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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

    __table_args__ = (
        Index("ix_nodes_name", "name"),
        Index("ix_nodes_environment", "environment"),
        Index("ix_nodes_status", "status"),
    )

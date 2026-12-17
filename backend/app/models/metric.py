"""Time-series telemetry metric model."""

from datetime import datetime
import uuid
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class Metric(Base):
    __tablename__ = "metrics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    node_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False)
    cpu_percent: Mapped[float] = mapped_column(Float, nullable=False)
    memory_percent: Mapped[float] = mapped_column(Float, nullable=False)
    disk_percent: Mapped[float] = mapped_column(Float, nullable=False)
    net_rx_bytes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    net_tx_bytes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    uptime_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    app_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ssl_expiry_days: Mapped[float | None] = mapped_column(Float, nullable=True)
    dns_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    availability: Mapped[float | None] = mapped_column(Float, nullable=True)
    metric_availability: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="container_agent")
    container_restarts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    container_health: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    node = relationship("Node", back_populates="metrics")

    __table_args__ = (
        Index("ix_metrics_node_recorded", "node_id", "recorded_at"),
        Index("ix_metrics_recorded_at", "recorded_at"),
    )

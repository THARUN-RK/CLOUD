"""AI anomaly detection event model."""

from datetime import datetime
import uuid
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class AnomalyEvent(Base):
    __tablename__ = "anomaly_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    node_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False)
    metric_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("metrics.id", ondelete="SET NULL"), nullable=True)
    detector: Mapped[str] = mapped_column(String(64), nullable=False, default="isolation_forest")
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    node = relationship("Node", back_populates="anomalies")

    __table_args__ = (
        Index("ix_anomaly_events_node_detected", "node_id", "detected_at"),
        Index("ix_anomaly_events_severity", "severity"),
    )

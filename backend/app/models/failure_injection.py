"""Failure injection ground-truth tracking model."""

from datetime import datetime
import uuid
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class FailureInjection(Base):
    __tablename__ = "failure_injections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    node_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("nodes.id", ondelete="SET NULL"), nullable=True)
    injection_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_container: Mapped[str] = mapped_column(String(128), nullable=False)
    parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        Index("ix_failure_injections_started", "started_at"),
        Index("ix_failure_injections_type", "injection_type"),
    )

"""Database-backed allowlist of Render service IDs permitted for self-healing restarts."""

import uuid
from sqlalchemy import Boolean, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class RenderServiceAllowlist(TimestampMixin, Base):
    __tablename__ = "render_service_allowlist"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    service_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    service_name: Mapped[str] = mapped_column(String(128), nullable=False)
    health_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (Index("ix_render_service_allowlist_service_id", "service_id"),)

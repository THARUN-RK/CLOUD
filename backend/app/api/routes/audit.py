"""Audit log query routes (admin and operator read-only)."""

from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.user import User

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    resource_type: str | None
    resource_id: str | None
    method: str
    path: str
    status_code: int
    ip_address: str | None
    details: dict | None
    created_at: datetime


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=500),
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    """Return recent audit log entries (admin only)."""
    return list(db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all())

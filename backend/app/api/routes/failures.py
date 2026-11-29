"""Failure injection ground-truth tracking routes (SIMULATED)."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.db.session import get_db
from app.models.failure_injection import FailureInjection
from app.models.user import User

router = APIRouter(prefix="/failures", tags=["failures"])


class FailureInjectionCreate(BaseModel):
    node_id: uuid.UUID | None = None
    injection_type: str = Field(min_length=2, max_length=64)
    target_container: str = Field(min_length=1, max_length=128)
    parameters: dict | None = None
    started_at: datetime | None = None


class FailureInjectionEnd(BaseModel):
    ended_at: datetime | None = None


class FailureInjectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    node_id: uuid.UUID | None
    injection_type: str
    target_container: str
    parameters: dict | None
    is_simulated: bool
    started_at: datetime
    ended_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime


@router.post("/injections", response_model=FailureInjectionOut, status_code=status.HTTP_201_CREATED)
def create_failure_injection(
    payload: FailureInjectionCreate,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> FailureInjection:
    settings = get_settings()
    if payload.target_container not in settings.allowed_containers_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Target '{payload.target_container}' is not in sample container allowlist",
        )
    inj = FailureInjection(
        node_id=payload.node_id,
        injection_type=payload.injection_type,
        target_container=payload.target_container,
        parameters=payload.parameters,
        is_simulated=True,
        started_at=payload.started_at or datetime.now(timezone.utc),
        created_by=current_user.id,
    )
    db.add(inj)
    db.commit()
    db.refresh(inj)
    return inj


@router.patch("/injections/{injection_id}/end", response_model=FailureInjectionOut)
def end_failure_injection(
    injection_id: uuid.UUID,
    payload: FailureInjectionEnd | None = None,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> FailureInjection:
    inj = db.get(FailureInjection, injection_id)
    if inj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Failure injection not found")
    inj.ended_at = (payload.ended_at if payload and payload.ended_at else None) or datetime.now(timezone.utc)
    db.commit()
    db.refresh(inj)
    return inj


@router.get("/injections", response_model=list[FailureInjectionOut])
def list_failure_injections(
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FailureInjection]:
    return list(db.scalars(select(FailureInjection).order_by(desc(FailureInjection.started_at)).limit(limit)).all())

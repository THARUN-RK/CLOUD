"""Render-native self-healing recovery and DB allowlist API routes."""

from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.allowlist import RenderServiceAllowlist
from app.models.node import Node
from app.models.recovery import RecoveryAction
from app.models.user import User
from app.schemas.recovery import RecoveryActionOut, RecoveryProposeRequest
from app.services import recovery_service

router = APIRouter(prefix="/recovery", tags=["recovery"])


class AllowlistCreate(BaseModel):
    service_id: str = Field(min_length=3, max_length=128)
    service_name: str = Field(min_length=2, max_length=128)
    health_url: str | None = Field(default=None, max_length=512)


class AllowlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: str
    service_name: str
    health_url: str | None
    is_active: bool
    created_at: datetime


@router.get("/allowlist", response_model=list[AllowlistOut])
def list_allowlist(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RenderServiceAllowlist]:
    return list(db.scalars(select(RenderServiceAllowlist).order_by(RenderServiceAllowlist.created_at.desc())).all())


@router.post("/allowlist", response_model=AllowlistOut, status_code=status.HTTP_201_CREATED)
def add_to_allowlist(
    payload: AllowlistCreate,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> RenderServiceAllowlist:
    existing = db.scalar(select(RenderServiceAllowlist).where(RenderServiceAllowlist.service_id == payload.service_id))
    if existing is not None:
        existing.service_name = payload.service_name
        existing.health_url = payload.health_url
        existing.is_active = True
        db.commit()
        db.refresh(existing)
        return existing
    entry = RenderServiceAllowlist(
        service_id=payload.service_id,
        service_name=payload.service_name,
        health_url=payload.health_url,
        is_active=True,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/allowlist/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_allowlist(
    service_id: str,
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> None:
    entry = db.scalar(select(RenderServiceAllowlist).where(RenderServiceAllowlist.service_id == service_id))
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service ID not in allowlist")
    entry.is_active = False
    db.commit()


@router.get("", response_model=list[RecoveryActionOut])
def list_recovery_actions(
    node_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecoveryAction]:
    stmt = select(RecoveryAction).order_by(desc(RecoveryAction.created_at)).limit(limit)
    if node_id is not None:
        stmt = stmt.where(RecoveryAction.node_id == node_id)
    if status_filter is not None:
        stmt = stmt.where(RecoveryAction.status == status_filter)
    return list(db.scalars(stmt).all())


@router.get("/{action_id}", response_model=RecoveryActionOut)
def get_recovery_action(
    action_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryAction:
    action = db.get(RecoveryAction, action_id)
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery action not found")
    return action


@router.post("/propose", response_model=RecoveryActionOut, status_code=status.HTTP_201_CREATED)
def propose(
    payload: RecoveryProposeRequest,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> RecoveryAction:
    node = db.get(Node, payload.node_id)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    return recovery_service.propose_recovery(
        db=db,
        user=current_user,
        node=node,
        target_container=payload.target_container,
        incident_id=payload.incident_id,
        action_type=payload.action_type,
        is_simulated=payload.is_simulated,
    )


@router.post("/{action_id}/submit", response_model=RecoveryActionOut)
def submit(
    action_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> RecoveryAction:
    action = db.get(RecoveryAction, action_id)
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery action not found")
    return recovery_service.submit_for_approval(db=db, user=current_user, recovery=action)


@router.post("/{action_id}/approve", response_model=RecoveryActionOut)
def approve(
    action_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> RecoveryAction:
    action = db.get(RecoveryAction, action_id)
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery action not found")
    return recovery_service.approve_recovery(db=db, user=current_user, recovery=action)


@router.post("/{action_id}/execute", response_model=RecoveryActionOut)
def execute(
    action_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> RecoveryAction:
    action = db.get(RecoveryAction, action_id)
    if action is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery action not found")
    return recovery_service.execute_recovery(db=db, user=current_user, recovery=action)

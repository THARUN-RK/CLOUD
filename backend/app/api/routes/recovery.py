"""Self-healing recovery API routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.node import Node
from app.models.recovery import RecoveryAction
from app.models.user import User
from app.schemas.recovery import RecoveryActionOut, RecoveryProposeRequest
from app.services import recovery_service

router = APIRouter(prefix="/recovery", tags=["recovery"])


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

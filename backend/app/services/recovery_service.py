"""Self-healing recovery state machine with allowlist, cooldown, max retries, and audit trail."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import time
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.audit import AuditLog
from app.models.incident import IncidentTimeline
from app.models.node import Node
from app.models.recovery import RecoveryAction
from app.models.user import User
from app.services.docker_proxy import DockerProxyClient, DockerProxyError


def _record_recovery_audit(
    db: Session,
    user: User,
    action_name: str,
    recovery: RecoveryAction,
    status_code: int = 200,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user.id,
            action=action_name,
            resource_type="recovery_action",
            resource_id=str(recovery.id),
            method="POST",
            path=f"/api/v1/recovery/{recovery.id}",
            status_code=status_code,
            details=details or {"status": recovery.status, "target_container": recovery.target_container},
        )
    )
    if recovery.incident_id is not None:
        db.add(
            IncidentTimeline(
                incident_id=recovery.incident_id,
                actor_id=user.id,
                event_type=action_name.lower(),
                message=f"Recovery '{recovery.target_container}' -> {recovery.status}",
                metadata_json=details,
            )
        )


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def propose_recovery(
    db: Session,
    user: User,
    node: Node,
    target_container: str,
    incident_id: uuid.UUID | None = None,
    action_type: str = "restart_container",
    is_simulated: bool = False,
) -> RecoveryAction:
    settings = get_settings()
    if target_container not in settings.allowed_containers_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Container '{target_container}' is not in RECOVERY_ALLOWED_CONTAINERS allowlist",
        )

    # Cooldown check against recent executed/approved actions for the same node + container
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.RECOVERY_COOLDOWN_SECONDS)
    recent = db.scalar(
        select(RecoveryAction)
        .where(
            RecoveryAction.node_id == node.id,
            RecoveryAction.target_container == target_container,
            RecoveryAction.status.in_(["executing", "verified", "failed"]),
        )
        .order_by(desc(RecoveryAction.updated_at))
        .limit(1)
    )
    if recent is not None and _ensure_utc(recent.updated_at) > cutoff:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Cooldown active for '{target_container}' ({settings.RECOVERY_COOLDOWN_SECONDS}s)",
        )

    recovery = RecoveryAction(
        incident_id=incident_id,
        node_id=node.id,
        target_container=target_container,
        action_type=action_type,
        status="proposed",
        proposed_by=user.id,
        is_simulated=is_simulated or node.is_simulated,
    )
    db.add(recovery)
    db.flush()
    _record_recovery_audit(db, user, "RECOVERY_PROPOSED", recovery, status_code=201)
    db.commit()
    db.refresh(recovery)
    return recovery


def submit_for_approval(db: Session, user: User, recovery: RecoveryAction) -> RecoveryAction:
    if recovery.status != "proposed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot submit recovery from '{recovery.status}' state",
        )
    recovery.status = "pending_approval"
    _record_recovery_audit(db, user, "RECOVERY_PENDING_APPROVAL", recovery)
    db.commit()
    db.refresh(recovery)
    return recovery


def approve_recovery(db: Session, user: User, recovery: RecoveryAction) -> RecoveryAction:
    if recovery.status not in {"proposed", "pending_approval"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot approve recovery in '{recovery.status}' state",
        )
    recovery.status = "approved"
    recovery.approved_by = user.id
    _record_recovery_audit(db, user, "RECOVERY_APPROVED", recovery)
    db.commit()
    db.refresh(recovery)
    return recovery


def execute_recovery(
    db: Session,
    user: User,
    recovery: RecoveryAction,
    docker_client: DockerProxyClient | None = None,
) -> RecoveryAction:
    settings = get_settings()
    if recovery.target_container not in settings.allowed_containers_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Container '{recovery.target_container}' is not allowlisted",
        )
    if recovery.status not in {"approved", "failed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Recovery must be 'approved' (or 'failed' for retry) before execution; current='{recovery.status}'",
        )
    if recovery.retry_count >= settings.RECOVERY_MAX_RETRIES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Max retries ({settings.RECOVERY_MAX_RETRIES}) reached for this recovery action",
        )

    # Cooldown check on re-execution
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.RECOVERY_COOLDOWN_SECONDS)
    other_recent = db.scalar(
        select(RecoveryAction)
        .where(
            RecoveryAction.id != recovery.id,
            RecoveryAction.node_id == recovery.node_id,
            RecoveryAction.target_container == recovery.target_container,
            RecoveryAction.status.in_(["executing", "verified"]),
        )
        .order_by(desc(RecoveryAction.updated_at))
        .limit(1)
    )
    if other_recent is not None and _ensure_utc(other_recent.updated_at) > cutoff:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Cooldown active for '{recovery.target_container}'",
        )

    recovery.status = "executing"
    recovery.retry_count += 1
    _record_recovery_audit(db, user, "RECOVERY_EXECUTING", recovery)
    db.commit()

    proxy = docker_client or DockerProxyClient()
    start = time.perf_counter()
    try:
        proxy.restart_container(recovery.target_container)
        healthy, msg = proxy.verify_container_healthy(recovery.target_container)
        duration_ms = int((time.perf_counter() - start) * 1000)
        recovery.duration_ms = duration_ms
        if healthy:
            recovery.status = "verified"
            recovery.result_message = msg
            _record_recovery_audit(
                db, user, "RECOVERY_VERIFIED", recovery, details={"duration_ms": duration_ms, "message": msg}
            )
        else:
            recovery.status = "failed"
            recovery.result_message = msg
            _record_recovery_audit(
                db, user, "RECOVERY_FAILED", recovery, status_code=500, details={"duration_ms": duration_ms, "message": msg}
            )
    except DockerProxyError as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        recovery.duration_ms = duration_ms
        recovery.status = "failed"
        recovery.result_message = str(exc)
        _record_recovery_audit(
            db, user, "RECOVERY_FAILED", recovery, status_code=500, details={"duration_ms": duration_ms, "error": str(exc)}
        )

    db.commit()
    db.refresh(recovery)
    return recovery

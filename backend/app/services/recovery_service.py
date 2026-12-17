"""Render-native self-healing recovery state machine with DB allowlist, cooldown, max retries, and audit trail."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import time
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_credentials
from app.models.allowlist import RenderServiceAllowlist
from app.models.audit import AuditLog
from app.models.incident import IncidentTimeline
from app.models.integration import CloudIntegration
from app.models.node import Node
from app.models.recovery import RecoveryAction
from app.models.user import User
from app.providers.registry import get_adapter
from app.services.render_provider import RenderApiProvider, RenderProviderError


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
            details=details or {"status": recovery.status, "target_service_id": recovery.target_container},
        )
    )
    if recovery.incident_id is not None:
        db.add(
            IncidentTimeline(
                incident_id=recovery.incident_id,
                actor_id=user.id,
                event_type=action_name.lower(),
                message=f"Render recovery '{recovery.target_container}' -> {recovery.status}",
                metadata_json=details,
            )
        )


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _get_allowlisted_service(db: Session, service_id: str) -> RenderServiceAllowlist:
    entry = db.scalar(
        select(RenderServiceAllowlist).where(
            RenderServiceAllowlist.service_id == service_id,
            RenderServiceAllowlist.is_active.is_(True),
        )
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Render service '{service_id}' is not in the DB allowlist",
        )
    return entry


def propose_recovery(
    db: Session,
    user: User,
    node: Node,
    target_container: str,
    incident_id: uuid.UUID | None = None,
    action_type: str = "restart_render_service",
    is_simulated: bool = False,
) -> RecoveryAction:
    settings = get_settings()
    adapter = get_adapter(node.cloud_provider)
    if adapter is not None and not adapter.capabilities.supports_restart:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Recovery restart is unsupported for provider '{node.cloud_provider}'",
        )
    _get_allowlisted_service(db, target_container)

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
        provider=node.cloud_provider,
        action_type=action_type,
        action_supported=True,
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
    provider: RenderApiProvider | None = None,
) -> RecoveryAction:
    settings = get_settings()
    allow_entry = _get_allowlisted_service(db, recovery.target_container)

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

    node = db.get(Node, recovery.node_id)
    health_url = allow_entry.health_url or (node.health_url if node else None)
    provider_name = (recovery.provider or (node.cloud_provider if node else "render")).lower()

    start = time.perf_counter()
    if provider is not None or provider_name == "render":
        api_key_override: str | None = None
        if provider is None and not settings.RENDER_API_KEY and node and node.integration_id:
            integration = db.get(CloudIntegration, node.integration_id)
            if integration is not None:
                creds = json.loads(decrypt_credentials(integration.encrypted_credentials))
                api_key_override = str(creds.get("api_token") or "") or None
        render_provider = provider or (
            RenderApiProvider(api_key=api_key_override) if api_key_override is not None else RenderApiProvider()
        )
        try:
            render_provider.restart_service(recovery.target_container)
            healthy, msg = render_provider.verify_service_healthy(
                health_url=health_url,
                timeout_seconds=15.0,
                poll_interval_seconds=0.5,
            )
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
        except RenderProviderError as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            recovery.duration_ms = duration_ms
            recovery.status = "failed"
            recovery.result_message = str(exc)
            _record_recovery_audit(
                db, user, "RECOVERY_FAILED", recovery, status_code=500, details={"duration_ms": duration_ms, "error": str(exc)}
            )
    else:
        adapter = get_adapter(provider_name)
        integration = db.get(CloudIntegration, node.integration_id) if (node and node.integration_id) else None
        if adapter is None or not adapter.capabilities.supports_restart:
            duration_ms = int((time.perf_counter() - start) * 1000)
            recovery.duration_ms = duration_ms
            recovery.status = "failed"
            recovery.result_message = f"Provider '{provider_name}' does not support automated restarts"
            _record_recovery_audit(
                db, user, "RECOVERY_FAILED", recovery, status_code=400, details={"duration_ms": duration_ms, "error": recovery.result_message}
            )
        elif integration is None:
            duration_ms = int((time.perf_counter() - start) * 1000)
            recovery.duration_ms = duration_ms
            recovery.status = "failed"
            recovery.result_message = f"No CloudIntegration linked to node for provider '{provider_name}'"
            _record_recovery_audit(
                db, user, "RECOVERY_FAILED", recovery, status_code=400, details={"duration_ms": duration_ms, "error": recovery.result_message}
            )
        else:
            creds = json.loads(decrypt_credentials(integration.encrypted_credentials))
            res = adapter.restart_resource(creds, recovery.target_container, health_url=health_url)
            duration_ms = int((time.perf_counter() - start) * 1000)
            recovery.duration_ms = duration_ms
            recovery.result_message = res.message
            if res.success:
                recovery.status = "verified"
                _record_recovery_audit(
                    db,
                    user,
                    "RECOVERY_VERIFIED",
                    recovery,
                    details={"provider": provider_name, "duration_ms": duration_ms, "message": res.message},
                )
            else:
                recovery.status = "failed"
                _record_recovery_audit(
                    db,
                    user,
                    "RECOVERY_FAILED",
                    recovery,
                    status_code=500,
                    details={"provider": provider_name, "duration_ms": duration_ms, "message": res.message},
                )

    db.commit()
    db.refresh(recovery)
    return recovery

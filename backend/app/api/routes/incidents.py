"""Incident management, timeline, and Root Cause Analysis routes."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.incident import Incident, IncidentTimeline
from app.models.metric import Metric
from app.models.user import User
from app.schemas.incident import (
    IncidentDetailOut,
    IncidentOut,
    IncidentTimelineOut,
    IncidentTransitionRequest,
    RCAResultOut,
)
from app.services.rca_engine import evaluate_root_cause

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentOut])
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    node_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Incident]:
    """List incidents with optional status, severity, and node filters."""
    stmt = select(Incident).order_by(desc(Incident.created_at)).limit(limit)
    if status_filter is not None:
        stmt = stmt.where(Incident.status == status_filter)
    if severity is not None:
        stmt = stmt.where(Incident.severity == severity)
    if node_id is not None:
        stmt = stmt.where(Incident.node_id == node_id)
    return list(db.scalars(stmt).all())


@router.get("/{incident_id}", response_model=IncidentDetailOut)
def get_incident(
    incident_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IncidentDetailOut:
    """Get incident details along with its chronological timeline."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    timeline = list(
        db.scalars(
            select(IncidentTimeline)
            .where(IncidentTimeline.incident_id == incident.id)
            .order_by(IncidentTimeline.created_at.asc())
        ).all()
    )
    out = IncidentDetailOut.model_validate(incident)
    out.timeline = [IncidentTimelineOut.model_validate(item) for item in timeline]
    return out


@router.post("/{incident_id}/analyze-rca", response_model=RCAResultOut)
def analyze_incident_rca(
    incident_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> RCAResultOut:
    """Run the 4-rule RCA engine against the latest metric for the incident's node."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    latest = db.scalar(
        select(Metric)
        .where(Metric.node_id == incident.node_id)
        .order_by(desc(Metric.recorded_at))
        .limit(1)
    )
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No metrics available for this incident's node",
        )

    snapshot = {
        "cpu_percent": latest.cpu_percent,
        "memory_percent": latest.memory_percent,
        "disk_percent": latest.disk_percent,
        "app_latency_ms": latest.app_latency_ms,
        "error_rate": latest.error_rate,
        "probe_failures": 1 if (latest.source == "probe" and latest.error_rate >= 100.0) else 0,
        "container_restarts": latest.container_restarts,
        "container_health": latest.container_health,
    }
    rca = evaluate_root_cause(snapshot)

    incident.root_cause_rule = rca.rule_id
    incident.root_cause_confidence = rca.rule_match_score
    incident.root_cause_evidence = {
        "rule_name": rca.rule_name,
        "score_type": rca.score_type,
        "triggered_metrics": rca.evidence,
        "recommended_action": rca.recommended_action,
    }
    db.add(
        IncidentTimeline(
            incident_id=incident.id,
            actor_id=current_user.id,
            event_type="root_cause_analyzed",
            message=f"RCA matched '{rca.rule_id}' (rule_match_score={rca.rule_match_score})",
            metadata_json=incident.root_cause_evidence,
        )
    )
    db.commit()

    return RCAResultOut(
        incident_id=incident.id,
        rule_id=rca.rule_id,
        rule_name=rca.rule_name,
        rule_match_score=rca.rule_match_score,
        score_type=rca.score_type,
        evidence=rca.evidence,
        recommended_action=rca.recommended_action,
    )


@router.post("/{incident_id}/acknowledge", response_model=IncidentOut)
def acknowledge_incident(
    incident_id: uuid.UUID,
    payload: IncidentTransitionRequest | None = None,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> Incident:
    """Acknowledge an open incident (open -> acknowledged)."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    if incident.status != "open":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot acknowledge incident in '{incident.status}' state",
        )

    now = datetime.now(timezone.utc)
    incident.status = "acknowledged"
    incident.acknowledged_by = current_user.id
    incident.acknowledged_at = now

    note = payload.note if payload and payload.note else "Incident acknowledged"
    db.add(
        IncidentTimeline(
            incident_id=incident.id,
            actor_id=current_user.id,
            event_type="acknowledged",
            message=note,
        )
    )
    db.commit()
    db.refresh(incident)
    return incident


@router.post("/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(
    incident_id: uuid.UUID,
    payload: IncidentTransitionRequest | None = None,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> Incident:
    """Resolve an open or acknowledged incident (open|acknowledged -> resolved)."""
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    if incident.status not in {"open", "acknowledged"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot resolve incident in '{incident.status}' state",
        )

    now = datetime.now(timezone.utc)
    incident.status = "resolved"
    incident.resolved_by = current_user.id
    incident.resolved_at = now

    note = payload.note if payload and payload.note else "Incident resolved"
    db.add(
        IncidentTimeline(
            incident_id=incident.id,
            actor_id=current_user.id,
            event_type="resolved",
            message=note,
        )
    )
    db.commit()
    db.refresh(incident)
    return incident

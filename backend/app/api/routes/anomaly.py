"""Anomaly detection API routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.anomaly import AnomalyEvent
from app.models.node import Node
from app.models.user import User
from app.schemas.anomaly import (
    AnomalyAnalyzeRequest,
    AnomalyAnalyzeResponse,
    AnomalyEventOut,
    AnomalyStatisticsOut,
)
from app.services.anomaly_service import analyze_node_metrics

router = APIRouter(prefix="/anomaly", tags=["anomaly"])


@router.post("/analyze", response_model=AnomalyAnalyzeResponse)
def analyze_anomaly(
    payload: AnomalyAnalyzeRequest,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> AnomalyAnalyzeResponse:
    """Analyze a node's recent telemetry window with IsolationForest + Z-score."""
    node = db.get(Node, payload.node_id)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")

    try:
        event, z_anom, z_max, incident_id, incident_created = analyze_node_metrics(
            db=db,
            node=node,
            window_size=payload.window_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    return AnomalyAnalyzeResponse(
        anomaly=AnomalyEventOut.model_validate(event),
        z_score_anomaly=z_anom,
        z_score_max=z_max,
        incident_created=incident_created,
        incident_id=incident_id,
    )


@router.get("/history", response_model=list[AnomalyEventOut])
def get_anomaly_history(
    node_id: uuid.UUID | None = Query(default=None),
    severity: str | None = Query(default=None),
    is_anomaly: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AnomalyEvent]:
    """Return anomaly detection history with optional filters."""
    stmt = select(AnomalyEvent).order_by(desc(AnomalyEvent.detected_at)).limit(limit)
    if node_id is not None:
        stmt = stmt.where(AnomalyEvent.node_id == node_id)
    if severity is not None:
        stmt = stmt.where(AnomalyEvent.severity == severity)
    if is_anomaly is not None:
        stmt = stmt.where(AnomalyEvent.is_anomaly == is_anomaly)
    return list(db.scalars(stmt).all())


@router.get("/statistics", response_model=AnomalyStatisticsOut)
def get_anomaly_statistics(
    node_id: uuid.UUID | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnomalyStatisticsOut:
    """Return aggregate anomaly detection statistics."""
    base_filter = []
    if node_id is not None:
        base_filter.append(AnomalyEvent.node_id == node_id)

    total_events = int(db.scalar(select(func.count(AnomalyEvent.id)).where(*base_filter)) or 0)
    total_anomalies = int(
        db.scalar(select(func.count(AnomalyEvent.id)).where(*base_filter, AnomalyEvent.is_anomaly.is_(True))) or 0
    )
    avg_score_val = db.scalar(select(func.avg(AnomalyEvent.anomaly_score)).where(*base_filter))

    sev_rows = db.execute(
        select(AnomalyEvent.severity, func.count(AnomalyEvent.id))
        .where(*base_filter)
        .group_by(AnomalyEvent.severity)
    ).all()
    by_severity = {str(sev): int(cnt) for sev, cnt in sev_rows}

    return AnomalyStatisticsOut(
        total_events=total_events,
        total_anomalies=total_anomalies,
        anomaly_rate=round(total_anomalies / total_events, 4) if total_events > 0 else 0.0,
        by_severity=by_severity,
        avg_score=round(float(avg_score_val), 6) if avg_score_val is not None else None,
    )

"""Telemetry ingestion and metric query routes."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import hash_node_api_key
from app.db.session import get_db
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User
from app.schemas.monitoring import MetricIngestRequest, MetricOut
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/metrics", tags=["metrics"])


def get_node_by_api_key(
    x_node_key: str | None = Header(default=None, alias="X-Node-Key"),
    db: Session = Depends(get_db),
) -> Node:
    """Authenticate a telemetry agent using its per-node API key."""
    if not x_node_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Node-Key header",
        )
    key_hash = hash_node_api_key(x_node_key)
    node = db.scalar(select(Node).where(Node.api_key_hash == key_hash))
    if node is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid node API key",
        )
    return node


@router.post("/ingest", response_model=MetricOut, status_code=status.HTTP_201_CREATED)
async def ingest_metric(
    payload: MetricIngestRequest,
    node: Node = Depends(get_node_by_api_key),
    db: Session = Depends(get_db),
) -> Metric:
    """Ingest a telemetry sample from an authenticated node agent and broadcast via WebSocket."""
    now = datetime.now(timezone.utc)
    metric = Metric(
        node_id=node.id,
        cpu_percent=payload.cpu_percent,
        memory_percent=payload.memory_percent,
        disk_percent=payload.disk_percent,
        net_rx_bytes=payload.net_rx_bytes,
        net_tx_bytes=payload.net_tx_bytes,
        uptime_seconds=payload.uptime_seconds,
        app_latency_ms=payload.app_latency_ms,
        container_restarts=payload.container_restarts,
        container_health=payload.container_health,
        is_simulated=payload.is_simulated or node.is_simulated,
        recorded_at=payload.recorded_at or now,
    )
    node.last_seen_at = now
    node.last_telemetry_at = now
    node.status = "online"

    db.add(metric)
    db.commit()
    db.refresh(metric)

    metric_out = MetricOut.model_validate(metric)
    await ws_manager.broadcast(
        {
            "event": "metric_ingested",
            "node_name": node.name,
            "data": metric_out.model_dump(mode="json"),
        }
    )
    return metric


@router.get("/latest", response_model=list[MetricOut])
def get_latest_metrics(
    node_id: uuid.UUID | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Metric]:
    """Return the latest metric sample per node (or for a specific node_id)."""
    if node_id is not None:
        latest = db.scalar(
            select(Metric)
            .where(Metric.node_id == node_id)
            .order_by(desc(Metric.recorded_at))
            .limit(1)
        )
        return [latest] if latest is not None else []

    nodes = list(db.scalars(select(Node)).all())
    results: list[Metric] = []
    for node in nodes:
        latest = db.scalar(
            select(Metric)
            .where(Metric.node_id == node.id)
            .order_by(desc(Metric.recorded_at))
            .limit(1)
        )
        if latest is not None:
            results.append(latest)
    return results


@router.get("/history", response_model=list[MetricOut])
def get_metric_history(
    node_id: uuid.UUID = Query(...),
    limit: int = Query(default=100, ge=1, le=2000),
    source: str | None = Query(default=None, description="Filter by source: 'probe', 'agent' (non-probe), or exact source name"),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Metric]:
    """Return chronological metric history for a node (optionally filtered by source)."""
    stmt = select(Metric).where(Metric.node_id == node_id)
    if source == "agent":
        stmt = stmt.where(Metric.source != "probe")
    elif source:
        stmt = stmt.where(Metric.source == source)
    rows = list(
        db.scalars(
            stmt.order_by(desc(Metric.recorded_at)).limit(limit)
        ).all()
    )
    rows.reverse()
    return rows

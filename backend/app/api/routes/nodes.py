"""Node registration, inventory, per-node metric ingest, and health probing routes."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.security import generate_node_api_key, hash_node_api_key
from app.db.session import get_db
from app.models.failure_injection import FailureInjection
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User
from app.schemas.monitoring import (
    MetricIngestRequest,
    MetricOut,
    NodeOut,
    NodeRegisterRequest,
    NodeRegisterResponse,
)
from app.services.prober import probe_node
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/nodes", tags=["nodes"])


@router.post("/register", response_model=NodeRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_node(
    payload: NodeRegisterRequest,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> NodeRegisterResponse:
    """Register a monitored node and return its per-node API key once (hashed at rest)."""
    existing = db.scalar(select(Node).where(Node.name == payload.name))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Node '{payload.name}' already exists",
        )

    raw_key = generate_node_api_key()
    node = Node(
        name=payload.name,
        hostname=payload.hostname,
        ip_address=payload.ip_address,
        environment=payload.environment,
        node_type=payload.node_type,
        health_url=payload.health_url,
        render_service_id=payload.render_service_id,
        probe_status="HEALTHY",
        is_simulated=payload.is_simulated,
        api_key_hash=hash_node_api_key(raw_key),
        status="online",
        os_info=payload.os_info,
        cpu_cores=payload.cpu_cores,
        memory_total_mb=payload.memory_total_mb,
        disk_total_gb=payload.disk_total_gb,
    )
    db.add(node)
    db.commit()
    db.refresh(node)
    return NodeRegisterResponse(node=NodeOut.model_validate(node), api_key=raw_key)


@router.get("", response_model=list[NodeOut])
def list_nodes(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Node]:
    """List all registered nodes."""
    return list(db.scalars(select(Node).order_by(Node.created_at.desc())).all())


@router.get("/{node_id}", response_model=NodeOut)
def get_node(
    node_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Node:
    """Get a single node by ID."""
    node = db.get(Node, node_id)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    return node


@router.post("/{node_id}/metrics", response_model=MetricOut, status_code=status.HTTP_201_CREATED)
async def ingest_node_metrics(
    node_id: uuid.UUID,
    payload: MetricIngestRequest,
    x_node_key: str | None = Header(default=None, alias="X-Node-Key"),
    db: Session = Depends(get_db),
) -> Metric:
    """Ingest container-level telemetry for a specific node using its per-node X-Node-Key."""
    if not x_node_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Node-Key header")

    key_hash = hash_node_api_key(x_node_key)
    node = db.get(Node, node_id)
    if node is None or node.api_key_hash != key_hash:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid node ID or API key")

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
        error_rate=payload.error_rate,
        source=payload.source or "container_agent",
        container_restarts=payload.container_restarts,
        container_health=payload.container_health,
        is_simulated=payload.is_simulated or node.is_simulated,
        recorded_at=payload.recorded_at or now,
    )
    node.last_seen_at = now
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


@router.post("/{node_id}/probe")
async def trigger_node_probe(
    node_id: uuid.UUID,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> dict:
    """Trigger an immediate external /health probe for a node."""
    node = db.get(Node, node_id)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    return await probe_node(db, node)


@router.post("/{node_id}/chaos-log", status_code=status.HTTP_201_CREATED)
def log_node_chaos_ground_truth(
    node_id: uuid.UUID,
    payload: dict,
    x_node_key: str | None = Header(default=None, alias="X-Node-Key"),
    db: Session = Depends(get_db),
) -> dict:
    """Record chaos injection start/end timestamps from an authenticated node."""
    if not x_node_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Node-Key header")
    node = db.get(Node, node_id)
    if node is None or node.api_key_hash != hash_node_api_key(x_node_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid node ID or API key")

    started_at = datetime.fromisoformat(payload["started_at"]) if payload.get("started_at") else datetime.now(timezone.utc)
    ended_at = datetime.fromisoformat(payload["ended_at"]) if payload.get("ended_at") else None
    inj = FailureInjection(
        node_id=node.id,
        injection_type=str(payload.get("injection_type", "unknown")),
        target_container=str(payload.get("target_container", node.name)),
        parameters=payload.get("parameters"),
        is_simulated=True,
        started_at=started_at,
        ended_at=ended_at,
    )
    db.add(inj)
    db.commit()
    db.refresh(inj)
    return {"id": str(inj.id), "is_simulated": True}

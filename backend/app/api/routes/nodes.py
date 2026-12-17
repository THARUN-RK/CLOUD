"""Node registration, inventory, per-node metric ingest, and health probing routes."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.security import generate_node_api_key, hash_node_api_key, verify_node_api_key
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
    NodeUpdateRequest,
)
from app.services.anomaly_service import analyze_node_metrics
from app.services.prober import derive_health_url, probe_node
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/nodes", tags=["nodes"])


def _require_node_access(node: Node | None, current_user: User) -> Node:
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    if current_user.role != "admin" and node.owner_id not in (None, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this service")
    return node


@router.post("/register", response_model=NodeRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_node(
    payload: NodeRegisterRequest,
    current_user: User = Depends(require_roles("admin", "operator")),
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
    derived_health_url = payload.health_url
    if not derived_health_url:
        derived_health_url = derive_health_url(payload.service_url, payload.hostname, payload.cloud_provider)

    node = Node(
        name=payload.name,
        hostname=payload.hostname,
        ip_address=payload.ip_address,
        environment=payload.environment,
        cloud_provider=payload.cloud_provider.lower(),
        platform=payload.platform,
        application_name=payload.application_name,
        region=payload.region,
        monitoring_method=payload.monitoring_method,
        integration_id=payload.integration_id,
        external_resource_id=payload.external_resource_id,
        node_type=payload.node_type,
        service_url=payload.service_url,
        health_url=derived_health_url,
        render_service_id=payload.render_service_id,
        description=payload.description,
        is_paused=False,
        owner_id=current_user.id,
        probe_interval_seconds=payload.probe_interval_seconds,
        probe_status="UNKNOWN",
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Node]:
    """List all registered nodes authorized for the current user."""
    stmt = select(Node).order_by(Node.created_at.desc())
    if current_user.role == "operator":
        stmt = stmt.where((Node.owner_id.is_(None)) | (Node.owner_id == current_user.id))
    return list(db.scalars(stmt).all())


@router.get("/{node_id}", response_model=NodeOut)
def get_node(
    node_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Node:
    """Get a single node by ID."""
    node = db.get(Node, node_id)
    if current_user.role == "operator":
        return _require_node_access(node, current_user)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    return node


@router.patch("/{node_id}", response_model=NodeOut)
def update_node(
    node_id: uuid.UUID,
    payload: NodeUpdateRequest,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> Node:
    """Update monitoring configuration for a registered node."""
    node = _require_node_access(db.get(Node, node_id), current_user)

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] != node.name:
        dup = db.scalar(select(Node).where(Node.name == updates["name"]))
        if dup is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Node '{updates['name']}' already exists")
    if "cloud_provider" in updates and updates["cloud_provider"]:
        updates["cloud_provider"] = updates["cloud_provider"].lower()
    for field, value in updates.items():
        setattr(node, field, value)
    if not node.health_url:
        derived = derive_health_url(node.service_url, node.hostname, node.cloud_provider)
        if derived:
            node.health_url = derived

    db.commit()
    db.refresh(node)
    return node


@router.delete("/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_node(
    node_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> None:
    """Delete a monitored service and its associated history."""
    node = _require_node_access(db.get(Node, node_id), current_user)
    db.delete(node)
    db.commit()


@router.post("/{node_id}/pause", response_model=NodeOut)
async def pause_node_monitoring(
    node_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> Node:
    """Pause automated health checks for a service."""
    node = _require_node_access(db.get(Node, node_id), current_user)
    node.is_paused = True
    db.commit()
    db.refresh(node)
    await ws_manager.broadcast(
        {"event": "probe_updated", "data": {"node_id": str(node.id), "app_state": node.app_state, "is_paused": True}},
        owner_id=node.owner_id,
    )
    return node


@router.post("/{node_id}/resume", response_model=NodeOut)
async def resume_node_monitoring(
    node_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> Node:
    """Resume automated health checks for a service."""
    node = _require_node_access(db.get(Node, node_id), current_user)
    node.is_paused = False
    db.commit()
    db.refresh(node)
    await ws_manager.broadcast(
        {"event": "probe_updated", "data": {"node_id": str(node.id), "app_state": node.app_state, "is_paused": False}},
        owner_id=node.owner_id,
    )
    return node


@router.get("/{node_id}/health-checks", response_model=list[MetricOut])
def get_node_health_checks(
    node_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Metric]:
    """Return chronological external health-check history for a node."""
    _require_node_access(db.get(Node, node_id), current_user)
    rows = list(
        db.scalars(
            select(Metric)
            .where(Metric.node_id == node_id, Metric.source == "probe")
            .order_by(desc(Metric.recorded_at))
            .limit(limit)
        ).all()
    )
    rows.reverse()
    return rows


def _authenticate_node(db: Session, node_id: uuid.UUID, x_node_key: str | None) -> Node:
    """Authenticate a node using constant-time verification of X-Node-Key."""
    if not x_node_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Node-Key header")
    node = db.get(Node, node_id)
    if node is None or not verify_node_api_key(x_node_key, node.api_key_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid node ID or API key")
    return node


@router.post("/{node_id}/metrics", response_model=MetricOut, status_code=status.HTTP_201_CREATED)
async def ingest_node_metrics(
    node_id: uuid.UUID,
    payload: MetricIngestRequest,
    x_node_key: str | None = Header(default=None, alias="X-Node-Key"),
    db: Session = Depends(get_db),
) -> Metric:
    """Ingest container-level telemetry for a specific node using its per-node X-Node-Key."""
    node = _authenticate_node(db, node_id, x_node_key)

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
        request_count=payload.request_count,
        http_status=payload.http_status,
        ssl_expiry_days=payload.ssl_expiry_days,
        dns_ok=payload.dns_ok,
        availability=payload.availability if payload.availability is not None else 100.0,
        metric_availability=payload.metric_availability
        or {
            "cpu": True,
            "memory": True,
            "disk": payload.disk_percent > 0,
            "network": (payload.net_rx_bytes + payload.net_tx_bytes) > 0,
            "latency": payload.app_latency_ms is not None,
            "error_rate": True,
        },
        source=payload.source or "container_agent",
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
        },
        owner_id=node.owner_id,
    )

    try:
        event, _, _, incident_id, incident_created = analyze_node_metrics(db, node)
        if event.is_anomaly:
            await ws_manager.broadcast(
                {
                    "event": "anomaly_detected",
                    "node_id": str(node.id),
                    "node_name": node.name,
                    "severity": event.severity,
                    "incident_created": incident_created,
                    "incident_id": str(incident_id) if incident_id else None,
                },
                owner_id=node.owner_id,
            )
    except Exception:
        pass

    return metric


@router.post("/{node_id}/probe")
async def trigger_node_probe(
    node_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> dict:
    """Trigger an immediate external /health probe for a node (with DNS & SSL checks)."""
    node = _require_node_access(db.get(Node, node_id), current_user)
    if not node.health_url:
        derived = derive_health_url(node.service_url, node.hostname, node.cloud_provider)
        if derived:
            node.health_url = derived
            db.commit()
    if node.is_paused:
        node.is_paused = False
        db.commit()
    return await probe_node(db, node, check_tls_dns=True)


@router.post("/{node_id}/otel", response_model=MetricOut, status_code=status.HTTP_201_CREATED)
async def ingest_otel_metrics(
    node_id: uuid.UUID,
    payload: dict,
    x_node_key: str | None = Header(default=None, alias="X-Node-Key"),
    db: Session = Depends(get_db),
) -> Metric:
    """Ingest OpenTelemetry OTLP/HTTP JSON metrics mapped to CloudSentry telemetry model."""
    node = _authenticate_node(db, node_id, x_node_key)

    extracted: dict[str, float] = {}
    for rm in payload.get("resourceMetrics", []):
        for sm in rm.get("scopeMetrics", []):
            for m in sm.get("metrics", []):
                name = str(m.get("name", "")).lower()
                pts = m.get("gauge", {}).get("dataPoints") or m.get("sum", {}).get("dataPoints") or []
                if pts:
                    val = float(pts[-1].get("asDouble") or pts[-1].get("asInt") or 0.0)
                    extracted[name] = val

    now = datetime.now(timezone.utc)
    metric = Metric(
        node_id=node.id,
        cpu_percent=min(100.0, max(0.0, extracted.get("system.cpu.utilization", 0.0))),
        memory_percent=min(100.0, max(0.0, extracted.get("system.memory.utilization", 0.0))),
        disk_percent=min(100.0, max(0.0, extracted.get("system.filesystem.utilization", 0.0))),
        app_latency_ms=extracted.get("http.server.duration"),
        error_rate=extracted.get("http.server.error_rate", 0.0),
        request_count=int(extracted.get("http.server.request.count", 0)),
        availability=100.0,
        metric_availability={
            "cpu": "system.cpu.utilization" in extracted,
            "memory": "system.memory.utilization" in extracted,
            "disk": "system.filesystem.utilization" in extracted,
            "latency": "http.server.duration" in extracted,
        },
        source="opentelemetry",
        is_simulated=node.is_simulated,
        recorded_at=now,
    )
    node.last_seen_at = now
    node.last_telemetry_at = now
    node.status = "online"
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return metric


@router.post("/{node_id}/chaos-log", status_code=status.HTTP_201_CREATED)
def log_node_chaos_ground_truth(
    node_id: uuid.UUID,
    payload: dict,
    x_node_key: str | None = Header(default=None, alias="X-Node-Key"),
    db: Session = Depends(get_db),
) -> dict:
    """Record chaos injection start/end timestamps from an authenticated node."""
    node = _authenticate_node(db, node_id, x_node_key)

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

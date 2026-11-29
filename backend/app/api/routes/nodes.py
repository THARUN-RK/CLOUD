"""Node registration and inventory routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.security import generate_node_api_key, hash_node_api_key
from app.db.session import get_db
from app.models.node import Node
from app.models.user import User
from app.schemas.monitoring import NodeOut, NodeRegisterRequest, NodeRegisterResponse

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

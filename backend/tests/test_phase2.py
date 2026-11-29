"""Phase 2 tests: Node registration, node-key auth, metric ingest/query, and WebSocket stream."""

import pytest
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.models.node import Node
from app.models.user import User


def _make_user(db: Session, username: str, role: str) -> User:
    user = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password("Password123!"),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_node_registration_and_key_hashing(client, db_session: Session):
    viewer = _make_user(db_session, "p2_viewer", "viewer")
    operator = _make_user(db_session, "p2_operator", "operator")
    viewer_token = create_access_token(str(viewer.id), viewer.role)
    op_token = create_access_token(str(operator.id), operator.role)

    # Viewer cannot register nodes
    forbidden = client.post(
        "/api/v1/nodes/register",
        json={"name": "node-a", "hostname": "host-a"},
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert forbidden.status_code == 403

    # Operator can register a node; key is returned once and hashed in DB
    reg = client.post(
        "/api/v1/nodes/register",
        json={"name": "node-a", "hostname": "host-a", "environment": "local"},
        headers={"Authorization": f"Bearer {op_token}"},
    )
    assert reg.status_code == 201
    body = reg.json()
    raw_key = body["api_key"]
    assert raw_key.startswith("csn_")

    db_node = db_session.get(Node, body["node"]["id"]) if False else db_session.query(Node).filter_by(name="node-a").first()
    assert db_node is not None
    assert db_node.api_key_hash != raw_key
    assert db_node.api_key_hash == hash_node_api_key(raw_key)

    # Viewer can list & view nodes
    listed = client.get("/api/v1/nodes", headers={"Authorization": f"Bearer {viewer_token}"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_metric_ingest_latest_history_and_ws(client, db_session: Session):

    op = _make_user(db_session, "ws_op", "operator")
    op_token = create_access_token(str(op.id), op.role)

    reg = client.post(
        "/api/v1/nodes/register",
        json={"name": "local-ws-node", "hostname": "localhost"},
        headers={"Authorization": f"Bearer {op_token}"},
    )
    node_id = reg.json()["node"]["id"]
    node_key = reg.json()["api_key"]

    # Missing / invalid node key rejected
    assert client.post("/api/v1/metrics/ingest", json={"cpu_percent": 10, "memory_percent": 20, "disk_percent": 30}).status_code == 401
    assert client.post(
        "/api/v1/metrics/ingest",
        json={"cpu_percent": 10, "memory_percent": 20, "disk_percent": 30},
        headers={"X-Node-Key": "invalid-key"},
    ).status_code == 401

    # Unauthenticated WebSocket rejected
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/v1/ws/metrics?token=bad-token") as ws:
            ws.receive_json()

    # Authenticated WebSocket receives live broadcast on ingest
    with client.websocket_connect(f"/api/v1/ws/metrics?token={op_token}") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"
        assert hello["username"] == "ws_op"

        ingest = client.post(
            "/api/v1/metrics/ingest",
            json={
                "cpu_percent": 33.5,
                "memory_percent": 51.2,
                "disk_percent": 40.0,
                "app_latency_ms": 12.4,
                "container_restarts": 0,
                "container_health": {"orders-service": "healthy"},
            },
            headers={"X-Node-Key": node_key},
        )
        assert ingest.status_code == 201

        live_msg = ws.receive_json()
        assert live_msg["event"] == "metric_ingested"
        assert live_msg["node_name"] == "local-ws-node"
        assert live_msg["data"]["cpu_percent"] == 33.5

    # Latest and history endpoints return the persisted metric
    latest = client.get(f"/api/v1/metrics/latest?node_id={node_id}", headers={"Authorization": f"Bearer {op_token}"})
    assert latest.status_code == 200
    assert len(latest.json()) == 1
    assert latest.json()[0]["cpu_percent"] == 33.5

    history = client.get(f"/api/v1/metrics/history?node_id={node_id}&limit=10", headers={"Authorization": f"Bearer {op_token}"})
    assert history.status_code == 200
    assert len(history.json()) == 1

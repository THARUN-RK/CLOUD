"""Phase 5 tests: Self-healing allowlist, RBAC, cooldown, max retries, audit trail, and Docker proxy restart."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.models.audit import AuditLog
from app.models.node import Node
from app.models.user import User
from app.services import recovery_service
from app.services.docker_proxy import DockerProxyClient


def _seed_user(db: Session, username: str, role: str) -> User:
    u = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password("Password123!"),
        role=role,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _seed_node(db: Session, name: str) -> Node:
    n = Node(
        name=name,
        hostname="localhost",
        environment="local",
        is_simulated=False,
        api_key_hash=hash_node_api_key("p5-key"),
        status="online",
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def test_non_allowlisted_container_rejected(client, db_session: Session):
    op = _seed_user(db_session, "p5_op1", "operator")
    node = _seed_node(db_session, "p5-node-1")
    op_tok = create_access_token(str(op.id), op.role)

    resp = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "postgres-prod-host"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert resp.status_code == 403
    assert "allowlist" in resp.json()["detail"].lower()


def test_viewer_cannot_approve_recovery(client, db_session: Session):
    viewer = _seed_user(db_session, "p5_viewer", "viewer")
    op = _seed_user(db_session, "p5_op2", "operator")
    node = _seed_node(db_session, "p5-node-2")

    viewer_tok = create_access_token(str(viewer.id), viewer.role)
    op_tok = create_access_token(str(op.id), op.role)

    propose = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "cloudsentry-orders-service"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert propose.status_code == 201
    action_id = propose.json()["id"]

    # Viewer forbidden from submitting or approving
    assert client.post(
        f"/api/v1/recovery/{action_id}/approve",
        headers={"Authorization": f"Bearer {viewer_tok}"},
    ).status_code == 403


def test_recovery_state_machine_cooldown_and_audit(client, db_session: Session, monkeypatch: pytest.MonkeyPatch):
    op = _seed_user(db_session, "p5_op3", "operator")
    node = _seed_node(db_session, "p5-node-3")
    op_tok = create_access_token(str(op.id), op.role)

    # Mock docker-socket-proxy HTTP endpoints: POST /containers/{name}/restart & GET /containers/{name}/json
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "POST" and request.url.path.endswith("/restart"):
            return httpx.Response(204)
        if request.method == "GET" and request.url.path.endswith("/json"):
            return httpx.Response(
                200,
                json={"State": {"Running": True, "Status": "running", "Health": {"Status": "healthy"}}},
            )
        return httpx.Response(404)

    proxy_client = DockerProxyClient(
        base_url="http://docker-socket-proxy:2375",
        transport=httpx.MockTransport(handler),
    )
    monkeypatch.setattr(recovery_service, "DockerProxyClient", lambda: proxy_client)

    # 1. Proposed
    prop = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "cloudsentry-inventory-service"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert prop.status_code == 201
    assert prop.json()["status"] == "proposed"
    action_id = prop.json()["id"]

    # 2. Pending approval
    sub = client.post(
        f"/api/v1/recovery/{action_id}/submit",
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "pending_approval"

    # 3. Approved
    app_resp = client.post(
        f"/api/v1/recovery/{action_id}/approve",
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "approved"

    # 4. Execute -> Verified
    exe = client.post(
        f"/api/v1/recovery/{action_id}/execute",
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert exe.status_code == 200
    exe_body = exe.json()
    assert exe_body["status"] == "verified"
    assert exe_body["duration_ms"] is not None
    assert exe_body["retry_count"] == 1
    assert ("POST", "/containers/cloudsentry-inventory-service/restart") in calls
    assert ("GET", "/containers/cloudsentry-inventory-service/json") in calls

    # 5. Cooldown blocks repeat proposal for same node + container
    repeat = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "cloudsentry-inventory-service"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert repeat.status_code == 429

    # 6. Audit entries recorded for every state transition
    audit_actions = set(
        db_session.scalars(
            select(AuditLog.action).where(AuditLog.resource_id == str(action_id))
        ).all()
    )
    assert {
        "RECOVERY_PROPOSED",
        "RECOVERY_PENDING_APPROVAL",
        "RECOVERY_APPROVED",
        "RECOVERY_EXECUTING",
        "RECOVERY_VERIFIED",
    }.issubset(audit_actions)

"""Phase 5 tests (All-Render): DB allowlist, RBAC, cooldown, audit trail, and RenderApiProvider restart."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.models.allowlist import RenderServiceAllowlist
from app.models.audit import AuditLog
from app.models.node import Node
from app.models.user import User
from app.services import recovery_service
from app.services.render_provider import RenderApiProvider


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
        hostname="orders.onrender.com",
        environment="render",
        node_type="RENDER_SERVICE",
        health_url="https://orders.onrender.com/health",
        is_simulated=False,
        api_key_hash=hash_node_api_key("p5-key"),
        status="online",
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def test_non_allowlisted_service_rejected(client, db_session: Session):
    op = _seed_user(db_session, "p5_op1", "operator")
    node = _seed_node(db_session, "p5-node-1")
    op_tok = create_access_token(str(op.id), op.role)

    resp = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "srv-unlisted-postgres"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert resp.status_code == 403
    assert "allowlist" in resp.json()["detail"].lower()


def test_viewer_cannot_approve_or_modify_allowlist(client, db_session: Session):
    viewer = _seed_user(db_session, "p5_viewer", "viewer")
    op = _seed_user(db_session, "p5_op2", "operator")
    node = _seed_node(db_session, "p5-node-2")

    viewer_tok = create_access_token(str(viewer.id), viewer.role)
    op_tok = create_access_token(str(op.id), op.role)

    # Viewer cannot add to allowlist
    assert client.post(
        "/api/v1/recovery/allowlist",
        json={"service_id": "srv-orders-123", "service_name": "orders-service"},
        headers={"Authorization": f"Bearer {viewer_tok}"},
    ).status_code == 403

    # Operator adds to allowlist and proposes recovery
    assert client.post(
        "/api/v1/recovery/allowlist",
        json={"service_id": "srv-orders-123", "service_name": "orders-service"},
        headers={"Authorization": f"Bearer {op_tok}"},
    ).status_code == 201

    propose = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "srv-orders-123"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert propose.status_code == 201
    action_id = propose.json()["id"]

    # Viewer forbidden from approving
    assert client.post(
        f"/api/v1/recovery/{action_id}/approve",
        headers={"Authorization": f"Bearer {viewer_tok}"},
    ).status_code == 403


def test_render_recovery_state_machine_cooldown_and_audit(client, db_session: Session, monkeypatch: pytest.MonkeyPatch):
    op = _seed_user(db_session, "p5_op3", "operator")
    node = _seed_node(db_session, "p5-node-3")
    op_tok = create_access_token(str(op.id), op.role)

    db_session.add(
        RenderServiceAllowlist(
            service_id="srv-inv-999",
            service_name="inventory-service",
            health_url="https://inv.onrender.com/health",
            is_active=True,
        )
    )
    db_session.commit()

    api_calls: list[tuple[str, str]] = []
    health_calls: list[str] = []

    def api_handler(request: httpx.Request) -> httpx.Response:
        api_calls.append((request.method, request.url.path))
        assert request.headers.get("Authorization") == "Bearer rnd_test_secret_key"
        return httpx.Response(202, json={"id": "dep-123"})

    def health_handler(request: httpx.Request) -> httpx.Response:
        health_calls.append(str(request.url))
        return httpx.Response(200, json={"status": "healthy"})

    provider = RenderApiProvider(
        api_key="rnd_test_secret_key",
        api_transport=httpx.MockTransport(api_handler),
        health_transport=httpx.MockTransport(health_handler),
    )
    monkeypatch.setattr(recovery_service, "RenderApiProvider", lambda: provider)

    # 1. Proposed
    prop = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "srv-inv-999"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert prop.status_code == 201
    action_id = prop.json()["id"]

    # 2. Pending approval
    sub = client.post(f"/api/v1/recovery/{action_id}/submit", headers={"Authorization": f"Bearer {op_tok}"})
    assert sub.status_code == 200
    assert sub.json()["status"] == "pending_approval"

    # 3. Approved
    app_resp = client.post(f"/api/v1/recovery/{action_id}/approve", headers={"Authorization": f"Bearer {op_tok}"})
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "approved"

    # 4. Execute -> Verified via Render REST API + /health poll
    exe = client.post(f"/api/v1/recovery/{action_id}/execute", headers={"Authorization": f"Bearer {op_tok}"})
    assert exe.status_code == 200
    exe_body = exe.json()
    assert exe_body["status"] == "verified"
    assert exe_body["duration_ms"] is not None
    assert "rnd_test_secret_key" not in str(exe_body)
    assert ("POST", "/v1/services/srv-inv-999/restart") in api_calls
    assert "https://inv.onrender.com/health" in health_calls

    # 5. Cooldown blocks repeat proposal
    repeat = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "srv-inv-999"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert repeat.status_code == 429

    # 6. Audit entries recorded for every state transition
    audit_actions = set(
        db_session.scalars(select(AuditLog.action).where(AuditLog.resource_id == str(action_id))).all()
    )
    assert {
        "RECOVERY_PROPOSED",
        "RECOVERY_PENDING_APPROVAL",
        "RECOVERY_APPROVED",
        "RECOVERY_EXECUTING",
        "RECOVERY_VERIFIED",
    }.issubset(audit_actions)

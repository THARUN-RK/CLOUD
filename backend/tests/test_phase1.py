"""Phase 1 tests: OpenAPI/health, Auth, RBAC, Audit Middleware, and 10-model DB CRUD."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models import (
    AnomalyEvent,
    AuditLog,
    FailureInjection,
    Incident,
    IncidentTimeline,
    Metric,
    Node,
    OptimizationRecommendation,
    RecoveryAction,
    User,
)


def _create_user(db: Session, username: str, email: str, role: str, password: str = "Secret123!") -> User:
    user = User(
        username=username,
        email=email,
        hashed_password=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_health_and_openapi_docs(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "Swagger UI" in docs.text

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    assert "/api/v1/auth/login" in openapi.json()["paths"]


def test_register_login_refresh_and_me(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "username": "alice", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "viewer"

    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "username": "alice2", "password": "Password123!"},
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "alice", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "alice@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    tokens = login.json()
    assert "access_token" in tokens and "refresh_token" in tokens

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    assert "access_token" in refreshed.json()

    wrong_type = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert wrong_type.status_code == 401


def test_login_rate_limiting(client):
    for _ in range(10):
        resp = client.post(
            "/api/v1/auth/login",
            json={"username_or_email": "nobody", "password": "bad"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "nobody", "password": "bad"},
    )
    assert blocked.status_code == 429


def test_rbac_and_audit_logging(client, db_session: Session):
    viewer = _create_user(db_session, "viewer1", "viewer1@example.com", "viewer")
    operator = _create_user(db_session, "operator1", "operator1@example.com", "operator")
    admin = _create_user(db_session, "admin1", "admin1@example.com", "admin")

    viewer_token = create_access_token(str(viewer.id), viewer.role)
    operator_token = create_access_token(str(operator.id), operator.role)
    admin_token = create_access_token(str(admin.id), admin.role)

    # Viewer & Operator forbidden from admin endpoints
    assert client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {viewer_token}"}).status_code == 403
    assert client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {operator_token}"}).status_code == 403
    assert client.get("/api/v1/audit", headers={"Authorization": f"Bearer {viewer_token}"}).status_code == 403

    # Admin can list users and promote viewer to operator
    users_resp = client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert users_resp.status_code == 200
    assert len(users_resp.json()) == 3

    promote = client.patch(
        f"/api/v1/auth/users/{viewer.id}/role",
        json={"role": "operator"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "operator"

    # Audit log recorded the PATCH request
    audit_resp = client.get("/api/v1/audit", headers={"Authorization": f"Bearer {admin_token}"})
    assert audit_resp.status_code == 200
    logs = audit_resp.json()
    assert any(entry["method"] == "PATCH" and str(viewer.id) in entry["path"] for entry in logs)


def test_all_10_models_crud(db_session: Session):
    user = _create_user(db_session, "crud_admin", "crud@example.com", "admin")

    node = Node(
        name="local-node-1",
        hostname="localhost",
        ip_address="127.0.0.1",
        environment="local",
        is_simulated=False,
        api_key_hash="hashed-key-placeholder",
        status="online",
    )
    db_session.add(node)
    db_session.commit()
    db_session.refresh(node)

    metric = Metric(
        node_id=node.id,
        cpu_percent=42.5,
        memory_percent=61.0,
        disk_percent=55.2,
        net_rx_bytes=1024.0,
        net_tx_bytes=2048.0,
        uptime_seconds=3600.0,
        app_latency_ms=18.4,
        container_restarts=0,
        container_health={"api": "healthy"},
        is_simulated=False,
    )
    db_session.add(metric)
    db_session.commit()
    db_session.refresh(metric)

    anomaly = AnomalyEvent(
        node_id=node.id,
        metric_id=metric.id,
        detector="isolation_forest",
        anomaly_score=-0.25,
        severity="high",
        is_anomaly=True,
        details={"feature": "cpu_percent"},
    )
    db_session.add(anomaly)

    incident = Incident(
        node_id=node.id,
        title="High CPU Spike",
        description="CPU exceeded baseline",
        status="open",
        severity="high",
        root_cause_rule="cpu_saturation",
        root_cause_confidence=0.85,
        root_cause_evidence={"cpu_percent": 95.0},
        acknowledged_by=user.id,
    )
    db_session.add(incident)
    db_session.commit()
    db_session.refresh(incident)

    timeline = IncidentTimeline(
        incident_id=incident.id,
        actor_id=user.id,
        event_type="created",
        message="Incident auto-created",
    )
    recovery = RecoveryAction(
        incident_id=incident.id,
        node_id=node.id,
        target_container="sample-api",
        action_type="restart_container",
        status="proposed",
        proposed_by=user.id,
    )
    audit = AuditLog(
        user_id=user.id,
        action="TEST_ACTION",
        method="POST",
        path="/test",
        status_code=200,
    )
    opt = OptimizationRecommendation(
        node_id=node.id,
        category="idle_cpu",
        title="Downsize idle instance",
        description="Average CPU < 10%",
        estimated_monthly_savings_usd=12.5,
    )
    inj = FailureInjection(
        node_id=node.id,
        injection_type="cpu_stress",
        target_container="sample-api",
        created_by=user.id,
    )
    db_session.add_all([timeline, recovery, audit, opt, inj])
    db_session.commit()

    # Verify reads
    assert db_session.scalar(select(Node).where(Node.name == "local-node-1")) is not None
    assert db_session.scalar(select(Metric).where(Metric.node_id == node.id)) is not None
    assert db_session.scalar(select(AnomalyEvent).where(AnomalyEvent.node_id == node.id)) is not None
    assert db_session.scalar(select(Incident).where(Incident.node_id == node.id)) is not None
    assert db_session.scalar(select(IncidentTimeline).where(IncidentTimeline.incident_id == incident.id)) is not None
    assert db_session.scalar(select(RecoveryAction).where(RecoveryAction.node_id == node.id)) is not None
    assert db_session.scalar(select(AuditLog).where(AuditLog.action == "TEST_ACTION")) is not None
    assert db_session.scalar(select(OptimizationRecommendation).where(OptimizationRecommendation.node_id == node.id)) is not None
    assert db_session.scalar(select(FailureInjection).where(FailureInjection.node_id == node.id)) is not None

    # Update & Delete verification
    incident.status = "resolved"
    incident.resolved_by = user.id
    db_session.commit()
    assert db_session.get(Incident, incident.id).status == "resolved"

    db_session.delete(node)
    db_session.commit()
    assert db_session.get(Node, node.id) is None

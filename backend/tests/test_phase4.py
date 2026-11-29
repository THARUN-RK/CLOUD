"""Phase 4 tests: 4-rule RCA engine with fixed metric fixtures, incident lifecycle, timeline, and RBAC."""

from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.models.incident import Incident, IncidentTimeline
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User
from app.services.rca_engine import evaluate_root_cause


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
        api_key_hash=hash_node_api_key("p4-key"),
        status="online",
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def test_rca_rule_1_container_crash_loop():
    fixture = {
        "cpu_percent": 45.0,
        "memory_percent": 55.0,
        "disk_percent": 40.0,
        "app_latency_ms": 210.0,
        "container_restarts": 4,
        "container_health": {"orders-service": {"status": "restarting", "health": "unhealthy"}},
    }
    res = evaluate_root_cause(fixture)
    assert res.rule_id == "container_crash_loop"
    assert res.score_type == "rule_match_score"
    assert res.rule_match_score >= 0.85
    assert "container_restarts" in res.evidence
    assert "unhealthy_containers" in res.evidence


def test_rca_rule_2_cpu_saturation():
    fixture = {
        "cpu_percent": 96.2,
        "memory_percent": 52.0,
        "disk_percent": 40.0,
        "app_latency_ms": 145.0,
        "container_restarts": 0,
        "container_health": {},
    }
    res = evaluate_root_cause(fixture)
    assert res.rule_id == "cpu_saturation"
    assert res.score_type == "rule_match_score"
    assert res.rule_match_score >= 0.80
    assert res.evidence["cpu_percent"]["observed"] == 96.2


def test_rca_rule_3_memory_exhaustion():
    fixture = {
        "cpu_percent": 40.0,
        "memory_percent": 93.8,
        "disk_percent": 40.0,
        "app_latency_ms": 110.0,
        "container_restarts": 0,
        "container_health": {},
    }
    res = evaluate_root_cause(fixture)
    assert res.rule_id == "memory_exhaustion"
    assert res.score_type == "rule_match_score"
    assert res.rule_match_score >= 0.80
    assert res.evidence["memory_percent"]["observed"] == 93.8


def test_rca_rule_4_network_or_dependency_degradation():
    fixture = {
        "cpu_percent": 28.0,
        "memory_percent": 49.0,
        "disk_percent": 45.0,
        "app_latency_ms": 480.0,
        "container_restarts": 0,
        "container_health": {},
    }
    res = evaluate_root_cause(fixture)
    assert res.rule_id == "network_or_dependency_degradation"
    assert res.score_type == "rule_match_score"
    assert "app_latency_ms" in res.evidence


def test_incident_lifecycle_timeline_and_rbac(client, db_session: Session):
    viewer = _seed_user(db_session, "p4_viewer", "viewer")
    op = _seed_user(db_session, "p4_op", "operator")
    node = _seed_node(db_session, "p4-node")

    viewer_tok = create_access_token(str(viewer.id), viewer.role)
    op_tok = create_access_token(str(op.id), op.role)

    db_session.add(
        Metric(
            node_id=node.id,
            cpu_percent=95.5,
            memory_percent=60.0,
            disk_percent=42.0,
            app_latency_ms=160.0,
            container_restarts=0,
            is_simulated=False,
        )
    )
    inc = Incident(
        node_id=node.id,
        title="CPU Spike Incident",
        status="open",
        severity="high",
    )
    db_session.add(inc)
    db_session.commit()
    db_session.refresh(inc)
    db_session.add(IncidentTimeline(incident_id=inc.id, event_type="created", message="Opened"))
    db_session.commit()

    # Viewer cannot mutate or run RCA
    assert client.post(f"/api/v1/incidents/{inc.id}/analyze-rca", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
    assert client.post(f"/api/v1/incidents/{inc.id}/acknowledge", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
    assert client.post(f"/api/v1/incidents/{inc.id}/resolve", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403

    # Operator runs RCA
    rca_resp = client.post(
        f"/api/v1/incidents/{inc.id}/analyze-rca",
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert rca_resp.status_code == 200
    assert rca_resp.json()["rule_id"] == "cpu_saturation"
    assert rca_resp.json()["score_type"] == "rule_match_score"

    # Acknowledge: open -> acknowledged
    ack = client.post(
        f"/api/v1/incidents/{inc.id}/acknowledge",
        json={"note": "Investigating CPU spike"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    # Cannot acknowledge twice
    ack_again = client.post(
        f"/api/v1/incidents/{inc.id}/acknowledge",
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert ack_again.status_code == 409

    # Resolve: acknowledged -> resolved
    res = client.post(
        f"/api/v1/incidents/{inc.id}/resolve",
        json={"note": "Service recovered"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"

    # Detail includes full 4-step timeline
    detail = client.get(f"/api/v1/incidents/{inc.id}", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert detail.status_code == 200
    events = [t["event_type"] for t in detail.json()["timeline"]]
    assert events == ["created", "root_cause_analyzed", "acknowledged", "resolved"]

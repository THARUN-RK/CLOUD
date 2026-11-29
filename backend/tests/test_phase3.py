"""Phase 3 tests: ML feature pipeline, severity thresholds, anomaly API, and incident auto-creation."""

from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.ml.features import build_feature_dataframe, classify_severity
from app.models.incident import Incident, IncidentTimeline
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User


def _seed_user(db: Session, username: str, role: str) -> User:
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


def _seed_node(db: Session, name: str) -> Node:
    node = Node(
        name=name,
        hostname="localhost",
        environment="local",
        is_simulated=True,
        api_key_hash=hash_node_api_key("test-key"),
        status="online",
    )
    db.add(node)
    db.commit()
    db.refresh(node)
    return node


def test_feature_engineering_and_severity_thresholds():
    df = build_feature_dataframe(
        [
            {"cpu_percent": 20.0, "memory_percent": 50.0, "disk_percent": 40.0, "net_rx_bytes": 1000, "net_tx_bytes": 1000, "app_latency_ms": 20.0, "container_restarts": 0},
            {"cpu_percent": 30.0, "memory_percent": 52.0, "disk_percent": 40.0, "net_rx_bytes": 1100, "net_tx_bytes": 1050, "app_latency_ms": 24.0, "container_restarts": 0},
        ]
    )
    assert len(df) == 2
    assert df["cpu_roll_mean"].iloc[-1] == 25.0

    assert classify_severity(0.05) == (False, "low")
    assert classify_severity(-0.06) == (True, "medium")
    assert classify_severity(-0.15) == (True, "high")
    assert classify_severity(-0.25) == (True, "critical")


def test_anomaly_analyze_history_stats_and_auto_incident(client, db_session: Session):
    viewer = _seed_user(db_session, "p3_viewer", "viewer")
    op = _seed_user(db_session, "p3_op", "operator")
    node = _seed_node(db_session, "p3-node")

    viewer_tok = create_access_token(str(viewer.id), viewer.role)
    op_tok = create_access_token(str(op.id), op.role)

    # RBAC: viewer cannot trigger analysis
    assert client.post(
        "/api/v1/anomaly/analyze",
        json={"node_id": str(node.id)},
        headers={"Authorization": f"Bearer {viewer_tok}"},
    ).status_code == 403

    base_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    # Insert 5 realistic normal baseline metrics
    normal_samples = [
        (23.5, 50.8, 43.2, 21.0),
        (26.2, 52.4, 43.4, 23.5),
        (24.1, 51.2, 43.5, 20.8),
        (27.0, 53.1, 43.6, 22.9),
        (25.3, 51.9, 43.7, 21.7),
    ]
    for i, (cpu_v, mem_v, disk_v, lat_v) in enumerate(normal_samples):
        db_session.add(
            Metric(
                node_id=node.id,
                cpu_percent=cpu_v,
                memory_percent=mem_v,
                disk_percent=disk_v,
                net_rx_bytes=15000.0,
                net_tx_bytes=12000.0,
                app_latency_ms=lat_v,
                container_restarts=0,
                is_simulated=True,
                recorded_at=base_time + timedelta(seconds=10 * i),
            )
        )
    db_session.commit()

    normal_resp = client.post(
        "/api/v1/anomaly/analyze",
        json={"node_id": str(node.id), "window_size": 5},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert normal_resp.status_code == 200
    assert normal_resp.json()["anomaly"]["is_anomaly"] is False
    assert normal_resp.json()["incident_created"] is False

    # Inject severe anomalous metrics
    for i in range(5, 8):
        db_session.add(
            Metric(
                node_id=node.id,
                cpu_percent=97.5,
                memory_percent=94.0,
                disk_percent=42.0,
                net_rx_bytes=15000.0,
                net_tx_bytes=12000.0,
                app_latency_ms=620.0,
                container_restarts=3,
                is_simulated=True,
                recorded_at=base_time + timedelta(seconds=10 * i),
            )
        )
    db_session.commit()

    anom_resp = client.post(
        "/api/v1/anomaly/analyze",
        json={"node_id": str(node.id), "window_size": 5},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert anom_resp.status_code == 200
    data = anom_resp.json()
    assert data["anomaly"]["is_anomaly"] is True
    assert data["z_score_anomaly"] is True
    assert data["incident_created"] is True
    assert data["incident_id"] is not None

    # Verify Incident + Timeline created in DB
    inc = db_session.scalar(select(Incident).where(Incident.node_id == node.id))
    assert inc is not None
    assert inc.status == "open"
    tl = db_session.scalar(select(IncidentTimeline).where(IncidentTimeline.incident_id == inc.id))
    assert tl is not None

    # History & statistics endpoints
    hist = client.get(f"/api/v1/anomaly/history?node_id={node.id}", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert hist.status_code == 200
    assert len(hist.json()) == 2

    stats = client.get(f"/api/v1/anomaly/statistics?node_id={node.id}", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert stats.status_code == 200
    assert stats.json()["total_events"] == 2
    assert stats.json()["total_anomalies"] == 1
    assert stats.json()["anomaly_rate"] == 0.5

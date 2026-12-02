"""All-Render Step 4 tests: PostgreSQL model persistence, cold-start guard, and error_rate/probe RCA fixtures."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_node_api_key
from app.models.incident import Incident
from app.models.metric import Metric
from app.models.ml_model import MLModelArtifact
from app.models.node import Node
from app.services import anomaly_service
from app.services.rca_engine import evaluate_root_cause


def test_model_persists_in_db_and_reloads_without_local_disk(db_session: Session):
    anomaly_service._IN_MEMORY_CACHE.clear()
    assert db_session.scalar(select(MLModelArtifact)) is None

    # First load trains in-memory and persists into DB
    bundle1 = anomaly_service.load_model_bundle_from_db(db_session)
    assert "pipeline" in bundle1
    row = db_session.scalar(select(MLModelArtifact).where(MLModelArtifact.model_name == "isolation_forest"))
    assert row is not None
    assert len(row.artifact_bytes) > 100

    # Clear in-memory cache and reload strictly from DB bytes
    anomaly_service._IN_MEMORY_CACHE.clear()
    bundle2 = anomaly_service.load_model_bundle_from_db(db_session)
    assert bundle2["thresholds"] == bundle1["thresholds"]


def test_cold_start_does_not_create_incident(db_session: Session):
    anomaly_service._IN_MEMORY_CACHE.clear()
    node = Node(
        name="render-cold-node",
        hostname="cold.onrender.com",
        environment="render",
        node_type="RENDER_SERVICE",
        probe_status="SLEEPING/COLD_START",
        api_key_hash=hash_node_api_key("cold-key"),
        status="waking_up",
    )
    db_session.add(node)
    db_session.commit()
    db_session.refresh(node)

    db_session.add(
        Metric(
            node_id=node.id,
            cpu_percent=0.0,
            memory_percent=0.0,
            disk_percent=0.0,
            app_latency_ms=5000.0,
            error_rate=100.0,
            source="probe",
        )
    )
    db_session.commit()

    event, _, _, incident_id, incident_created = anomaly_service.analyze_node_metrics(db_session, node, window_size=5)
    assert event is not None
    assert incident_created is False
    assert incident_id is None
    assert db_session.scalar(select(Incident).where(Incident.node_id == node.id)) is None


def test_rca_fixture_with_error_rate_and_probe_failures():
    fixture = {
        "cpu_percent": 32.0,
        "memory_percent": 48.0,
        "disk_percent": 20.0,
        "app_latency_ms": 450.0,
        "error_rate": 35.0,
        "probe_failures": 3,
        "container_restarts": 0,
        "container_health": {},
    }
    res = evaluate_root_cause(fixture)
    assert res.rule_id == "network_or_dependency_degradation"
    assert res.score_type == "rule_match_score"
    assert "error_rate" in res.evidence
    assert "probe_failures" in res.evidence

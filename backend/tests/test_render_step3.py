"""All-Render Step 3 tests: Sample services safe chaos endpoints, caps, token auth, auto-expiry, and DB ground truth."""

from pathlib import Path
import sys
import time

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "sample_services"))

import inventory_service  # noqa: E402
from app.core.security import hash_node_api_key  # noqa: E402
from app.models.failure_injection import FailureInjection  # noqa: E402
from app.models.node import Node  # noqa: E402


def test_chaos_token_protection_and_caps(monkeypatch):
    # 1. Missing CHAOS_TOKEN -> 503
    monkeypatch.delenv("CHAOS_TOKEN", raising=False)
    with TestClient(inventory_service.app) as c:
        r = c.get("/chaos/status")
        assert r.status_code == 503

    # 2. Wrong token -> 401
    monkeypatch.setenv("CHAOS_TOKEN", "secret-chaos-token")
    with TestClient(inventory_service.app) as c:
        r_bad = c.get("/chaos/status", headers={"X-Chaos-Token": "wrong"})
        assert r_bad.status_code == 401

        # 3. Parameter caps enforced (422)
        assert c.post("/chaos/cpu-burn", json={"seconds": 999}, headers={"X-Chaos-Token": "secret-chaos-token"}).status_code == 422
        assert c.post("/chaos/memory-pressure", json={"mb": 512, "duration_seconds": 5}, headers={"X-Chaos-Token": "secret-chaos-token"}).status_code == 422
        assert c.post("/chaos/latency", json={"ms": 9999, "duration_seconds": 5}, headers={"X-Chaos-Token": "secret-chaos-token"}).status_code == 422


def test_chaos_error_rate_auto_expiry_and_crash_confirm(monkeypatch):
    monkeypatch.setenv("CHAOS_TOKEN", "secret-chaos-token")
    crashed_codes: list[int] = []
    inventory_service.chaos_state.exit_fn = lambda code: crashed_codes.append(code)

    with TestClient(inventory_service.app) as c:
        # Inject 100% error rate for 1 second
        inj = c.post(
            "/chaos/error-rate",
            json={"percent": 100.0, "duration_seconds": 1},
            headers={"X-Chaos-Token": "secret-chaos-token"},
        )
        assert inj.status_code == 200
        assert inj.json()["demo_only"] is True

        # /health fails with 500 during window
        assert c.get("/health").status_code == 500

        # Auto-expires after 1s
        time.sleep(1.15)
        assert c.get("/health").status_code == 200

        # Crash requires confirm=true
        assert c.post("/chaos/crash", json={"confirm": False}, headers={"X-Chaos-Token": "secret-chaos-token"}).status_code == 400
        cr = c.post("/chaos/crash", json={"confirm": True}, headers={"X-Chaos-Token": "secret-chaos-token"})
        assert cr.status_code == 202
        time.sleep(0.3)
        assert crashed_codes == [1]


def test_node_chaos_log_writes_ground_truth_to_db(client, db_session: Session):
    raw_key = "csn_chaos_node_key"
    node = Node(
        name="render-inv-chaos",
        hostname="inv.onrender.com",
        environment="render",
        node_type="RENDER_SERVICE",
        api_key_hash=hash_node_api_key(raw_key),
        status="online",
    )
    db_session.add(node)
    db_session.commit()
    db_session.refresh(node)

    resp = client.post(
        f"/api/v1/nodes/{node.id}/chaos-log",
        json={
            "injection_type": "latency_injection",
            "target_container": "inventory-service",
            "parameters": {"ms": 500, "duration_seconds": 15},
        },
        headers={"X-Node-Key": raw_key},
    )
    assert resp.status_code == 201
    assert resp.json()["is_simulated"] is True

    row = db_session.scalar(select(FailureInjection).where(FailureInjection.node_id == node.id))
    assert row is not None
    assert row.injection_type == "latency_injection"
    assert row.is_simulated is True

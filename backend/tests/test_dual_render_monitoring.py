"""End-to-end verification tests for all 9 dual Render monitoring scenarios."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.node import Node
from app.models.user import User
from app.services.prober import probe_node
from app.services.render_provider import RenderApiProvider


def _auth_header(client: TestClient, db_session: Session, username: str = "admin_dual", role: str = "admin") -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"{username}@example.com", "username": username, "password": "Password123!"},
    )
    assert reg.status_code in (201, 409)
    if role == "admin":
        u = db_session.scalar(select(User).where(User.username == username))
        if u:
            u.role = "admin"
            db_session.commit()
    login = client.post("/api/v1/auth/login", json={"username_or_email": username, "password": "Password123!"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_scenarios_1_2_3_external_probing_states_and_node_update(client: TestClient, db_session: Session) -> None:
    """Scenarios 1, 2, 3: Online, Unavailable (Offline), Cold Start, plus PATCH node config."""
    headers = _auth_header(client, db_session, "admin_ext")
    reg = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "orders-render-app",
            "hostname": "orders-render-app.onrender.com",
            "service_url": "https://orders-render-app.onrender.com",
            "render_service_id": "srv-orders-123",
            "cloud_provider": "render",
            "platform": "web_service",
            "monitoring_method": "both",
            "node_type": "RENDER_SERVICE",
        },
    )
    assert reg.status_code == 201
    node_data = reg.json()["node"]
    node_id = node_data["id"]
    assert node_data["health_url"] == "https://orders-render-app.onrender.com/health"
    assert node_data["app_state"] == "UNKNOWN"
    assert node_data["telemetry_status"] == "NOT_INSTALLED"

    # Update node configuration via PATCH
    upd = client.patch(
        f"/api/v1/nodes/{node_id}",
        headers=headers,
        json={"probe_interval_seconds": 15, "render_service_id": "srv-orders-456"},
    )
    assert upd.status_code == 200
    assert upd.json()["probe_interval_seconds"] == 15
    assert upd.json()["render_service_id"] == "srv-orders-456"

    node = db_session.get(Node, uuid.UUID(node_id))
    assert node is not None

    # Scenario 1: Service is ONLINE (200 OK)
    ok_client = AsyncMock()
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_client.get.return_value = ok_resp
    res1 = asyncio.run(probe_node(db_session, node, http_client=ok_client))
    assert res1["app_state"] == "HEALTHY"
    assert res1["http_status"] == 200
    assert res1["last_success_probe_at"] is not None

    # Scenario 3: Cold start (1st timeout -> SLEEPING / COLD_START, no incident)
    timeout_client = AsyncMock()
    timeout_client.get.side_effect = httpx.TimeoutException("cold start")
    res_cs = asyncio.run(probe_node(db_session, node, http_client=timeout_client))
    assert res_cs["app_state"] == "SLEEPING / COLD_START"
    assert res_cs["last_failure_probe_at"] is not None

    # Recover from cold start
    res_rec = asyncio.run(probe_node(db_session, node, http_client=ok_client))
    assert res_rec["app_state"] == "HEALTHY"
    assert res_rec["detail"] == "recovered_from_cold_start"

    # Scenario 2: Becomes unavailable (2 consecutive timeouts -> OFFLINE)
    asyncio.run(probe_node(db_session, node, http_client=timeout_client))
    res_off = asyncio.run(probe_node(db_session, node, http_client=timeout_client))
    assert res_off["app_state"] == "OFFLINE"

    hc = client.get(f"/api/v1/nodes/{node_id}/health-checks", headers=headers)
    assert hc.status_code == 200
    assert len(hc.json()) == 5


def test_scenarios_4_5_6_7_9_telemetry_stale_anomaly_incident_and_ws(client: TestClient, db_session: Session) -> None:
    """Scenarios 4, 5, 6, 7, 9: Telemetry ingest, stale detection, high CPU/latency anomalies, and WS broadcast."""
    headers = _auth_header(client, db_session, "admin_tel")
    token = headers["Authorization"].split(" ", 1)[1]
    reg = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "billing-render-app",
            "hostname": "billing-render-app.onrender.com",
            "service_url": "https://billing-render-app.onrender.com",
            "cloud_provider": "render",
            "platform": "web_service",
            "monitoring_method": "both",
            "node_type": "RENDER_SERVICE",
        },
    )
    assert reg.status_code == 201
    node_id = reg.json()["node"]["id"]
    node_key = reg.json()["api_key"]

    # Scenario 4 & 9: Send normal telemetry and verify WebSocket receives metric_ingested
    with client.websocket_connect(f"/api/v1/ws/metrics?token={token}") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"

        resp = client.post(
            f"/api/v1/nodes/{node_id}/metrics",
            headers={"X-Node-Key": node_key},
            json={
                "cpu_percent": 22.5,
                "memory_percent": 45.0,
                "disk_percent": 30.0,
                "uptime_seconds": 120.0,
                "app_latency_ms": 24.0,
                "error_rate": 0.0,
                "request_count": 15,
                "source": "container_agent",
            },
        )
        assert resp.status_code == 201
        ws_msg = ws.receive_json()
        assert ws_msg["event"] == "metric_ingested"
        assert ws_msg["data"]["node_id"] == node_id

    # Verify telemetry_status == ACTIVE and source=agent filter works
    node_get = client.get(f"/api/v1/nodes/{node_id}", headers=headers)
    assert node_get.status_code == 200
    assert node_get.json()["telemetry_status"] == "ACTIVE"

    agent_hist = client.get(f"/api/v1/metrics/history?node_id={node_id}&source=agent", headers=headers)
    assert agent_hist.status_code == 200
    assert len(agent_hist.json()) == 1

    # Scenario 6: High CPU usage triggers anomaly detection & auto-creates incident (without duplicates)
    for cpu_val in (96.0, 97.5):
        hi_cpu = client.post(
            f"/api/v1/nodes/{node_id}/metrics",
            headers={"X-Node-Key": node_key},
            json={
                "cpu_percent": cpu_val,
                "memory_percent": 55.0,
                "uptime_seconds": 140.0,
                "app_latency_ms": 40.0,
                "error_rate": 0.0,
                "request_count": 20,
                "source": "container_agent",
            },
        )
        assert hi_cpu.status_code == 201

    incidents = client.get("/api/v1/incidents", headers=headers).json()
    node_incidents = [i for i in incidents if i["node_id"] == node_id]
    assert len(node_incidents) == 1  # no duplicate incident for ongoing issue

    # Scenario 5: Application stops sending telemetry -> STALE
    node = db_session.get(Node, uuid.UUID(node_id))
    assert node is not None
    node.last_telemetry_at = datetime.now(timezone.utc) - timedelta(seconds=300)
    db_session.commit()

    stale_node = client.get(f"/api/v1/nodes/{node_id}", headers=headers).json()
    assert stale_node["telemetry_status"] == "STALE"

    # Scenario 7: High response latency on a separate node creates an incident
    reg2 = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "slow-render-app",
            "hostname": "slow-render-app.onrender.com",
            "service_url": "https://slow-render-app.onrender.com",
            "cloud_provider": "render",
            "platform": "web_service",
            "monitoring_method": "both",
            "node_type": "RENDER_SERVICE",
        },
    )
    node2_id = reg2.json()["node"]["id"]
    node2_key = reg2.json()["api_key"]
    hi_lat = client.post(
        f"/api/v1/nodes/{node2_id}/metrics",
        headers={"X-Node-Key": node2_key},
        json={
            "cpu_percent": 25.0,
            "memory_percent": 40.0,
            "uptime_seconds": 60.0,
            "app_latency_ms": 2500.0,
            "error_rate": 0.0,
            "request_count": 5,
            "source": "container_agent",
        },
    )
    assert hi_lat.status_code == 201
    incidents2 = [i for i in client.get("/api/v1/incidents", headers=headers).json() if i["node_id"] == node2_id]
    assert len(incidents2) == 1


def test_scenario_8_approved_allowlisted_restart_and_reusable_agent_middleware(client: TestClient, db_session: Session) -> None:
    """Scenario 8: Allowlisted Render restart with approval + audit log, plus reusable FastAPI middleware."""
    headers = _auth_header(client, db_session, "admin_rec")
    reg = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "heal-render-app",
            "hostname": "heal-render-app.onrender.com",
            "health_url": "https://heal-render-app.onrender.com/health",
            "render_service_id": "srv-heal-999",
            "cloud_provider": "render",
            "platform": "web_service",
            "node_type": "RENDER_SERVICE",
        },
    )
    node_id = reg.json()["node"]["id"]

    # Add to allowlist
    al = client.post(
        "/api/v1/recovery/allowlist",
        headers=headers,
        json={
            "service_id": "srv-heal-999",
            "service_name": "heal-render-app",
            "health_url": "https://heal-render-app.onrender.com/health",
        },
    )
    assert al.status_code == 201

    prop = client.post(
        "/api/v1/recovery/propose",
        headers=headers,
        json={"node_id": node_id, "target_container": "srv-heal-999", "action_type": "restart_render_service"},
    )
    assert prop.status_code == 201
    action_id = prop.json()["id"]
    assert client.post(f"/api/v1/recovery/{action_id}/submit", headers=headers).status_code == 200
    assert client.post(f"/api/v1/recovery/{action_id}/approve", headers=headers).status_code == 200

    with (
        patch.object(RenderApiProvider, "restart_service", return_value=None),
        patch.object(RenderApiProvider, "verify_service_healthy", return_value=(True, "healthy")),
    ):
        from app.core.config import get_settings

        settings = get_settings()
        orig_key = settings.RENDER_API_KEY
        settings.RENDER_API_KEY = "rnd_test_key"
        try:
            exe = client.post(f"/api/v1/recovery/{action_id}/execute", headers=headers)
        finally:
            settings.RENDER_API_KEY = orig_key
    assert exe.status_code == 200
    assert exe.json()["status"] == "verified"

    # Verify reusable Python agent FastAPI middleware
    import sys
    from pathlib import Path

    agent_dir = str(Path(__file__).resolve().parents[2] / "agents" / "python")
    if agent_dir not in sys.path:
        sys.path.insert(0, agent_dir)
    from cloudsentry_agent import attach_cloudsentry, collect_sample  # type: ignore

    sample_app = FastAPI()

    @sample_app.get("/ping")
    def ping():
        return {"ok": True}

    tracker = attach_cloudsentry(sample_app, service_name="demo-py")
    with TestClient(sample_app) as tc:
        assert tc.get("/ping").status_code == 200
    sample = collect_sample(tracker=tracker, service_name="demo-py")
    assert sample["request_count"] == 1
    assert sample["error_rate"] == 0.0
    assert sample["source"] == "container_agent"

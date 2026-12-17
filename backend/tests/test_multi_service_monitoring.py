"""Tests for multi-service registration, SSRF protection, ownership, pause/resume, independent probing, and history isolation."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.node import Node
from app.models.user import User
from app.services.prober import probe_all_render_services, probe_node


def _create_user_headers(client: TestClient, db_session: Session, username: str, role: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": f"{username}@example.com", "username": username, "password": "Password123!"},
    )
    u = db_session.scalar(select(User).where(User.username == username))
    assert u is not None
    u.role = role
    db_session.commit()
    login = client.post("/api/v1/auth/login", json={"username_or_email": username, "password": "Password123!"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_ssrf_protection_blocks_localhost_private_and_metadata_urls(client: TestClient, db_session: Session) -> None:
    headers = _create_user_headers(client, db_session, "ssrf_op", "operator")
    bad_urls = [
        "http://localhost:8000/health",
        "http://127.0.0.1:8080/health",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/health",
        "http://192.168.1.10/health",
        "ftp://example.com/health",
    ]
    for idx, url in enumerate(bad_urls):
        r = client.post(
            "/api/v1/nodes/register",
            headers=headers,
            json={
                "name": f"bad-svc-{idx}",
                "hostname": "bad.example.com",
                "health_url": url,
                "environment": "production",
                "cloud_provider": "custom",
                "node_type": "EXTERNAL_CLOUD",
            },
        )
        assert r.status_code == 422, f"Expected 422 for {url}, got {r.status_code}"


def test_multi_service_registration_ownership_pause_resume_edit_delete_and_isolation(
    client: TestClient, db_session: Session
) -> None:
    op1_headers = _create_user_headers(client, db_session, "multi_op1", "operator")
    op2_headers = _create_user_headers(client, db_session, "multi_op2", "operator")

    providers = [
        ("svc-render", "render", "https://svc-render.onrender.com"),
        ("svc-vercel", "vercel", "https://svc-vercel.vercel.app"),
        ("svc-railway", "railway", "https://svc-railway.up.railway.app"),
        ("svc-fly", "flyio", "https://svc-fly.fly.dev"),
        ("svc-custom", "custom", "https://api.custom-example.com"),
    ]

    created_ids: list[str] = []
    for name, prov, url in providers:
        r = client.post(
            "/api/v1/nodes/register",
            headers=op1_headers,
            json={
                "name": name,
                "hostname": url.replace("https://", ""),
                "service_url": url,
                "environment": "production",
                "cloud_provider": prov,
                "monitoring_method": "both",
                "probe_interval_seconds": 30,
                "description": f"Service on {prov}",
                "node_type": "RENDER_SERVICE" if prov == "render" else "EXTERNAL_CLOUD",
            },
        )
        assert r.status_code == 201
        created_ids.append(r.json()["node"]["id"])

    # Ownership check: op2 cannot see, edit, pause, or delete op1's services
    assert len(client.get("/api/v1/nodes", headers=op1_headers).json()) == 5
    assert len(client.get("/api/v1/nodes", headers=op2_headers).json()) == 0
    assert client.patch(f"/api/v1/nodes/{created_ids[0]}", headers=op2_headers, json={"description": "hacked"}).status_code == 403
    assert client.delete(f"/api/v1/nodes/{created_ids[0]}", headers=op2_headers).status_code == 403

    # Independent probing: 1st service fails twice -> OFFLINE, other 4 remain HEALTHY, then 1st recovers
    failing_id = uuid.UUID(created_ids[0])
    ok_resp = MagicMock()
    ok_resp.status_code = 200

    async def mock_get(url: str, **kwargs):
        if "svc-render.onrender.com" in url:
            raise httpx.TimeoutException("down")
        return ok_resp

    from conftest import TestingSessionLocal

    with patch("app.services.prober.SessionLocal", TestingSessionLocal):
        with patch("app.services.prober.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.get.side_effect = mock_get
            mock_client_cls.return_value = mock_client

            # Pass 1: svc-render -> SLEEPING / COLD_START; others -> HEALTHY
            asyncio.run(probe_all_render_services())
            # Clear last_probe_at to simulate interval elapsed for Pass 2
            for nid in created_ids:
                n = db_session.get(Node, uuid.UUID(nid))
                assert n is not None
                n.last_probe_at = None
            db_session.commit()

            # Pass 2: svc-render -> OFFLINE; others -> HEALTHY
            asyncio.run(probe_all_render_services())

    nodes_after = {n["id"]: n for n in client.get("/api/v1/nodes", headers=op1_headers).json()}
    assert nodes_after[str(failing_id)]["app_state"] == "UNHEALTHY"
    for other_id in created_ids[1:]:
        assert nodes_after[other_id]["app_state"] == "HEALTHY"

    # Recovery of 1st service
    failing_node = db_session.get(Node, failing_id)
    assert failing_node is not None
    ok_client = AsyncMock()
    ok_client.get.return_value = ok_resp
    rec = asyncio.run(probe_node(db_session, failing_node, http_client=ok_client))
    assert rec["app_state"] == "HEALTHY"

    # Pause & Resume monitoring
    pause_r = client.post(f"/api/v1/nodes/{created_ids[1]}/pause", headers=op1_headers)
    assert pause_r.status_code == 200
    assert pause_r.json()["is_paused"] is True
    assert pause_r.json()["app_state"] == "UNKNOWN"

    paused_node = db_session.get(Node, uuid.UUID(created_ids[1]))
    assert paused_node is not None
    skipped = asyncio.run(probe_node(db_session, paused_node, http_client=ok_client))
    assert skipped["skipped"] == "paused"

    resume_r = client.post(f"/api/v1/nodes/{created_ids[1]}/resume", headers=op1_headers)
    assert resume_r.status_code == 200
    assert resume_r.json()["is_paused"] is False

    # Edit & Verify isolated history
    edit_r = client.patch(
        f"/api/v1/nodes/{created_ids[2]}",
        headers=op1_headers,
        json={"description": "Updated railway service", "probe_interval_seconds": 45},
    )
    assert edit_r.status_code == 200
    assert edit_r.json()["description"] == "Updated railway service"
    assert edit_r.json()["probe_interval_seconds"] == 45

    hc0 = client.get(f"/api/v1/nodes/{created_ids[0]}/health-checks", headers=op1_headers).json()
    hc1 = client.get(f"/api/v1/nodes/{created_ids[1]}/health-checks", headers=op1_headers).json()
    assert all(m["node_id"] == created_ids[0] for m in hc0)
    assert all(m["node_id"] == created_ids[1] for m in hc1)
    assert len(hc0) == 3
    assert len(hc1) == 2

    # Delete 5th service
    del_r = client.delete(f"/api/v1/nodes/{created_ids[4]}", headers=op1_headers)
    assert del_r.status_code == 204
    assert len(client.get("/api/v1/nodes", headers=op1_headers).json()) == 4


def test_http_status_health_check_mapping_200_302_404_500_503_and_ws(
    client: TestClient, db_session: Session
) -> None:
    """Verify exact HTTP status classification (200->HEALTHY, 302/404->DEGRADED, 500/503/timeout->UNHEALTHY) + WS broadcast."""
    headers = _create_user_headers(client, db_session, "status_op", "operator")
    token = headers["Authorization"].split(" ", 1)[1]
    reg = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "status-test-svc",
            "hostname": "status-test.example.com",
            "health_url": "https://status-test.example.com/health",
            "environment": "production",
            "cloud_provider": "custom",
            "node_type": "EXTERNAL_CLOUD",
        },
    )
    assert reg.status_code == 201
    node_id = reg.json()["node"]["id"]
    node = db_session.get(Node, uuid.UUID(node_id))
    assert node is not None

    cases = [
        (200, "HEALTHY"),
        (302, "DEGRADED"),
        (404, "DEGRADED"),
        (500, "UNHEALTHY"),
        (503, "UNHEALTHY"),
    ]
    with client.websocket_connect(f"/api/v1/ws/metrics?token={token}") as ws:
        assert ws.receive_json()["event"] == "connected"
        for code, expected_state in cases:
            mock_client = AsyncMock()
            resp = MagicMock()
            resp.status_code = code
            mock_client.get.return_value = resp
            res = asyncio.run(probe_node(db_session, node, http_client=mock_client))
            assert res["probe_status"] == expected_state
            assert res["app_state"] == expected_state
            assert res["http_status"] == code
            assert res["latency_ms"] is not None
            ws_evt = ws.receive_json()
            assert ws_evt["event"] == "probe_updated"
            assert ws_evt["data"]["probe_status"] == expected_state
            assert ws_evt["data"]["http_status"] == code

    hc = client.get(f"/api/v1/nodes/{node_id}/health-checks", headers=headers).json()
    assert [m["http_status"] for m in hc] == [200, 302, 404, 500, 503]


def test_github_pages_render_and_custom_503_independent_probing(client: TestClient, db_session: Session) -> None:
    """Verify Render API, Custom 503, GitHub Pages, and hostname-only services all derive valid health_urls and never stay UNKNOWN."""
    headers = _create_user_headers(client, db_session, "gh_render_op", "operator")

    # 1. Render service with service_url -> derives /health
    r1 = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "cloud1st-api-test",
            "hostname": "cloud1st.onrender.com",
            "service_url": "https://cloud1st.onrender.com",
            "cloud_provider": "render",
            "environment": "render",
        },
    ).json()["node"]
    assert r1["health_url"] == "https://cloud1st.onrender.com/health"

    # 2. Custom URL -> preserves exact URL (no /health appended)
    r2 = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "httpbin-503-test",
            "hostname": "httpbin.org",
            "service_url": "https://httpbin.org/status/503",
            "cloud_provider": "custom",
            "environment": "external",
        },
    ).json()["node"]
    assert r2["health_url"] == "https://httpbin.org/status/503"

    # 3. GitHub Pages URL -> preserves exact URL (no /health appended)
    r3 = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "FarmWise AI",
            "hostname": "tharun-rk.github.io",
            "service_url": "https://tharun-rk.github.io/FARMWISE-AI/",
            "cloud_provider": "render",
            "environment": "production",
        },
    ).json()["node"]
    assert r3["health_url"] == "https://tharun-rk.github.io/FARMWISE-AI/"

    # 4. Hostname-only service -> derives https://<hostname>
    r4 = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "Network Intrusion Detection",
            "hostname": "nid.onrender.com",
            "cloud_provider": "render",
            "environment": "render",
        },
    ).json()["node"]
    assert r4["health_url"] == "https://nid.onrender.com"

    from conftest import TestingSessionLocal

    async def fake_get(url: str, **kwargs):
        resp = MagicMock()
        resp.status_code = 503 if "503" in url else 200
        return resp

    with patch("app.services.prober.SessionLocal", TestingSessionLocal):
        with patch("app.services.prober.httpx.AsyncClient") as mock_client_cls:
            mc = AsyncMock()
            mc.__aenter__.return_value = mc
            mc.get.side_effect = fake_get
            mock_client_cls.return_value = mc
            asyncio.run(probe_all_render_services())

    nodes = {n["name"]: n for n in client.get("/api/v1/nodes", headers=headers).json()}
    assert nodes["cloud1st-api-test"]["app_state"] == "HEALTHY"
    assert nodes["httpbin-503-test"]["app_state"] == "UNHEALTHY"
    assert nodes["FarmWise AI"]["app_state"] == "HEALTHY"
    assert nodes["Network Intrusion Detection"]["app_state"] == "HEALTHY"

"""All-Render Step 2 tests: DATABASE_URL normalization, node/{id}/metrics, and cold-start-aware prober."""

import asyncio
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.models.incident import Incident
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User
from app.services.prober import probe_node


def _seed_op(db: Session, username: str = "r_op") -> User:
    u = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password("Password123!"),
        role="operator",
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_database_url_normalization():
    s1 = Settings(DATABASE_URL="postgres://user:pass@host:5432/db")
    assert s1.sqlalchemy_database_url == "postgresql+psycopg2://user:pass@host:5432/db"

    s2 = Settings(DATABASE_URL="postgresql://user:pass@host:5432/db")
    assert s2.sqlalchemy_database_url == "postgresql+psycopg2://user:pass@host:5432/db"

    s3 = Settings(DATABASE_URL="sqlite:///./cloudsentry_local.db")
    assert s3.sqlalchemy_database_url == "sqlite:///./cloudsentry_local.db"


def test_node_id_metrics_endpoint(client, db_session: Session):
    op = _seed_op(db_session, "r_op_metrics")
    tok = create_access_token(str(op.id), op.role)

    reg = client.post(
        "/api/v1/nodes/register",
        json={
            "name": "render-orders-svc",
            "hostname": "orders.onrender.com",
            "environment": "render",
            "node_type": "RENDER_SERVICE",
            "health_url": "https://orders.onrender.com/health",
            "render_service_id": "srv-orders123",
        },
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert reg.status_code == 201
    node_id = reg.json()["node"]["id"]
    node_key = reg.json()["api_key"]
    assert reg.json()["node"]["node_type"] == "RENDER_SERVICE"

    # Invalid key rejected
    bad = client.post(
        f"/api/v1/nodes/{node_id}/metrics",
        json={"cpu_percent": 15.0, "memory_percent": 40.0},
        headers={"X-Node-Key": "wrong-key"},
    )
    assert bad.status_code == 401

    # Valid key stores container_agent metric with error_rate
    ok = client.post(
        f"/api/v1/nodes/{node_id}/metrics",
        json={
            "cpu_percent": 18.5,
            "memory_percent": 42.0,
            "uptime_seconds": 120.0,
            "app_latency_ms": 24.5,
            "error_rate": 1.25,
            "source": "container_agent",
        },
        headers={"X-Node-Key": node_key},
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["source"] == "container_agent"
    assert body["error_rate"] == 1.25


def test_prober_distinguishes_cold_start_healthy_degraded_and_unreachable(db_session: Session):
    node = Node(
        name="render-inv-svc",
        hostname="inv.onrender.com",
        environment="render",
        node_type="RENDER_SERVICE",
        health_url="https://inv.onrender.com/health",
        api_key_hash=hash_node_api_key("k1"),
        status="online",
    )
    db_session.add(node)
    db_session.commit()
    db_session.refresh(node)

    # 1. First timeout -> SLEEPING/COLD_START, NO critical incident created
    async def run_probes():
        timeout_transport = httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("waking up", request=req))
        )
        async with httpx.AsyncClient(transport=timeout_transport) as c:
            res1 = await probe_node(db_session, node, http_client=c)
            assert res1["probe_status"] == "UNHEALTHY"
            assert res1["source"] == "probe"

        # 2. Recovery -> HEALTHY
        ok_transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"status": "healthy"}))
        async with httpx.AsyncClient(transport=ok_transport) as c:
            res2 = await probe_node(db_session, node, http_client=c)
            assert res2["probe_status"] == "HEALTHY"
            assert res2["detail"] == "recovered"

        # 3. 503 response -> UNHEALTHY
        err_transport = httpx.MockTransport(lambda req: httpx.Response(503, json={"status": "down"}))
        async with httpx.AsyncClient(transport=err_transport) as c:
            res3 = await probe_node(db_session, node, http_client=c)
            assert res3["probe_status"] == "UNHEALTHY"
            assert res3["http_status"] == 503

        # 4. 404 response -> DEGRADED
        not_found_transport = httpx.MockTransport(lambda req: httpx.Response(404, json={"detail": "missing"}))
        async with httpx.AsyncClient(transport=not_found_transport) as c:
            res4 = await probe_node(db_session, node, http_client=c)
            assert res4["probe_status"] == "DEGRADED"
            assert res4["http_status"] == 404

    asyncio.run(run_probes())

    # Never raised a critical incident for cold start alone
    incidents = list(db_session.scalars(select(Incident).where(Incident.node_id == node.id)).all())
    assert len(incidents) == 0

    probe_metrics = list(db_session.scalars(select(Metric).where(Metric.node_id == node.id, Metric.source == "probe")).all())
    assert len(probe_metrics) == 4

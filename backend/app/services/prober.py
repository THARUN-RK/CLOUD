"""External HTTP health prober with Render cold-start state distinction."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import time
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.metric import Metric
from app.models.node import Node

logger = logging.getLogger("cloudsentry.prober")


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


async def probe_node(
    db: Session,
    node: Node,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Probe a RENDER_SERVICE node's /health endpoint and distinguish cold starts."""
    if not node.health_url:
        return {"node_id": str(node.id), "probe_status": node.probe_status, "skipped": "no health_url"}

    settings = get_settings()
    now = datetime.now(timezone.utc)
    start = time.perf_counter()
    prev_status = node.probe_status
    prev_probe_at = _ensure_utc(node.last_probe_at)

    new_status = "HEALTHY"
    error_rate = 0.0
    latency_ms: float | None = None
    detail = "ok"

    try:
        if http_client is not None:
            resp = await http_client.get(node.health_url, timeout=settings.PROBE_TIMEOUT_SECONDS)
        else:
            async with httpx.AsyncClient(timeout=settings.PROBE_TIMEOUT_SECONDS) as client:
                resp = await client.get(node.health_url)

        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        if 200 <= resp.status_code < 300:
            # Check if recovering from a recent SLEEPING/COLD_START or slow wake-up
            within_window = (
                prev_probe_at is not None
                and (now - prev_probe_at).total_seconds() <= settings.COLD_START_RECOVERY_WINDOW_SECONDS
            )
            if prev_status == "SLEEPING/COLD_START" and within_window:
                detail = "recovered_from_cold_start"
            elif latency_ms >= 3000.0:
                new_status = "DEGRADED"
                detail = f"slow_health_response ({latency_ms}ms)"
            else:
                new_status = "HEALTHY"
            node.consecutive_failures = 0
            node.status = "online" if new_status == "HEALTHY" else "degraded"
        else:
            new_status = "DEGRADED"
            error_rate = 100.0
            node.consecutive_failures += 1
            node.status = "degraded"
            detail = f"http_{resp.status_code}"

    except (httpx.TimeoutException, httpx.ConnectError, httpx.RequestError) as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        node.consecutive_failures += 1
        error_rate = 100.0
        if node.consecutive_failures == 1:
            # First probe timeout/connect error on Render Free tier -> likely waking up
            new_status = "SLEEPING/COLD_START"
            node.status = "waking_up"
            detail = f"cold_start_suspected ({type(exc).__name__})"
        else:
            new_status = "UNREACHABLE"
            node.status = "offline"
            detail = f"unreachable ({type(exc).__name__})"

    node.probe_status = new_status
    node.last_probe_at = now
    if new_status == "HEALTHY":
        node.last_seen_at = now

    metric = Metric(
        node_id=node.id,
        cpu_percent=0.0,
        memory_percent=0.0,
        disk_percent=0.0,
        net_rx_bytes=0.0,
        net_tx_bytes=0.0,
        uptime_seconds=0.0,
        app_latency_ms=latency_ms,
        error_rate=error_rate,
        source="probe",
        container_restarts=0,
        container_health={"probe": {"status": new_status, "detail": detail}},
        is_simulated=node.is_simulated,
        recorded_at=now,
    )
    db.add(metric)
    db.commit()
    db.refresh(node)

    return {
        "node_id": str(node.id),
        "node_name": node.name,
        "probe_status": new_status,
        "latency_ms": latency_ms,
        "consecutive_failures": node.consecutive_failures,
        "detail": detail,
        "source": "probe",
    }


async def probe_all_render_services() -> None:
    """Scheduled job: probe all registered RENDER_SERVICE nodes with a health_url."""
    db = SessionLocal()
    try:
        nodes = list(
            db.scalars(
                select(Node).where(Node.node_type == "RENDER_SERVICE", Node.health_url.is_not(None))
            ).all()
        )
        async with httpx.AsyncClient() as client:
            for node in nodes:
                try:
                    res = await probe_node(db, node, http_client=client)
                    logger.info("Probe result: %s", res)
                except Exception:
                    logger.exception("Error probing node %s", node.name)
    finally:
        db.close()


async def fetch_render_service_status(service_id: str) -> dict[str, Any] | None:
    """Optional: pull live service status from the Render REST API."""
    settings = get_settings()
    if not settings.RENDER_API_KEY:
        return None
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"https://api.render.com/v1/services/{service_id}",
            headers={"Authorization": f"Bearer {settings.RENDER_API_KEY}", "Accept": "application/json"},
        )
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}"}
        return resp.json()

"""External agentless HTTP/SSL/DNS prober with Render cold-start state distinction."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import socket
import ssl
import time
from typing import Any
from urllib.parse import urlparse
import uuid

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import validate_external_url
from app.db.session import SessionLocal
from app.models.metric import Metric
from app.models.node import Node
from app.services.anomaly_service import analyze_node_metrics
from app.services.ws_manager import ws_manager

logger = logging.getLogger("cloudsentry.prober")
_ACTIVE_PROBE_IDS: set[uuid.UUID] = set()


def derive_health_url(
    service_url: str | None,
    hostname: str | None = None,
    cloud_provider: str | None = None,
) -> str | None:
    """Derive a default external health-check URL when health_url is not explicitly set."""
    if service_url and service_url.strip():
        cleaned = service_url.strip()
        prov = (cloud_provider or "").lower()
        if "github.io" in cleaned.lower() or prov in {"vercel", "netlify", "custom"}:
            return cleaned
        return f"{cleaned.rstrip('/')}/health"
    if hostname and "." in hostname:
        candidate = hostname.strip()
        if not candidate.startswith(("http://", "https://")):
            candidate = f"https://{candidate}"
        try:
            return validate_external_url(candidate)
        except ValueError:
            return None
    return None


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def check_dns_and_ssl(url: str) -> tuple[bool, float | None]:
    """Check DNS resolution and SSL certificate expiry days for a URL."""
    parsed = urlparse(url)
    host = parsed.hostname
    if not host:
        return False, None
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        socket.getaddrinfo(host, port)
        dns_ok = True
    except Exception:
        return False, None

    if parsed.scheme != "https":
        return dns_ok, None

    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=3.0) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert()
                not_after = cert.get("notAfter") if cert else None
                if not_after:
                    exp = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                    days = round((exp - datetime.now(timezone.utc)).total_seconds() / 86400.0, 1)
                    return dns_ok, days
    except Exception:
        pass
    return dns_ok, None


async def probe_node(
    db: Session,
    node: Node,
    http_client: httpx.AsyncClient | None = None,
    check_tls_dns: bool = False,
) -> dict[str, Any]:
    """Agentless external probe of a node's /health endpoint (HTTP, DNS, SSL, uptime) with SSRF & overlap guards."""
    if not node.health_url:
        return {"node_id": str(node.id), "probe_status": node.probe_status, "skipped": "no health_url"}
    if node.is_paused:
        return {"node_id": str(node.id), "probe_status": node.probe_status, "skipped": "paused"}
    if node.id in _ACTIVE_PROBE_IDS:
        return {"node_id": str(node.id), "probe_status": node.probe_status, "skipped": "probe_in_progress"}

    _ACTIVE_PROBE_IDS.add(node.id)
    try:
        return await _execute_probe(db, node, http_client=http_client, check_tls_dns=check_tls_dns)
    finally:
        _ACTIVE_PROBE_IDS.discard(node.id)


async def _execute_probe(
    db: Session,
    node: Node,
    http_client: httpx.AsyncClient | None = None,
    check_tls_dns: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    start = time.perf_counter()
    prev_status = node.probe_status
    prev_probe_at = _ensure_utc(node.last_probe_at)

    dns_ok: bool | None = None
    ssl_days: float | None = None
    if check_tls_dns:
        dns_ok, ssl_days = check_dns_and_ssl(node.health_url or "")

    new_status = "HEALTHY"
    error_rate = 0.0
    availability = 100.0
    http_status: int | None = None
    latency_ms: float | None = None
    detail = "ok"

    try:
        validate_external_url(node.health_url or "")
        if http_client is not None:
            resp = await http_client.get(node.health_url, timeout=settings.PROBE_TIMEOUT_SECONDS, follow_redirects=False)
        else:
            async with httpx.AsyncClient(timeout=settings.PROBE_TIMEOUT_SECONDS, follow_redirects=False) as client:
                resp = await client.get(node.health_url)

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        http_status = resp.status_code

        if 200 <= resp.status_code < 300:
            dns_ok = True if dns_ok is None else dns_ok
            if latency_ms >= 3000.0:
                new_status = "DEGRADED"
                detail = f"slow_health_response ({latency_ms}ms)"
            else:
                new_status = "HEALTHY"
                if prev_status in {"SLEEPING/COLD_START", "UNHEALTHY", "OFFLINE"} and prev_probe_at is not None:
                    detail = "recovered"
            node.consecutive_failures = 0
            node.status = "online" if new_status == "HEALTHY" else "degraded"
        elif 300 <= resp.status_code < 500:
            new_status = "DEGRADED"
            error_rate = 100.0
            availability = 0.0
            node.consecutive_failures += 1
            node.status = "degraded"
            detail = f"http_{resp.status_code}"
        else:
            # HTTP 5xx (500, 502, 503, 504, ...) -> UNHEALTHY
            new_status = "UNHEALTHY"
            error_rate = 100.0
            availability = 0.0
            node.consecutive_failures += 1
            node.status = "unhealthy"
            detail = f"http_{resp.status_code}"

    except ValueError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        node.consecutive_failures += 1
        error_rate = 100.0
        availability = 0.0
        new_status = "UNHEALTHY"
        node.status = "unhealthy"
        detail = f"invalid_url: {exc}"

    except (httpx.TimeoutException, httpx.ConnectError, httpx.RequestError) as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        node.consecutive_failures += 1
        error_rate = 100.0
        availability = 0.0
        exc_msg = str(exc).lower()
        is_ssl_err = isinstance(getattr(exc, "__cause__", None), ssl.SSLError) or "ssl" in exc_msg or "certificate" in exc_msg
        is_dns_err = isinstance(getattr(exc, "__cause__", None), socket.gaierror) or "name or service not known" in exc_msg or "getaddrinfo" in exc_msg
        new_status = "UNHEALTHY"
        node.status = "unhealthy"
        if is_ssl_err:
            detail = f"ssl_error ({type(exc).__name__})"
        elif is_dns_err:
            dns_ok = False
            detail = f"dns_failure ({type(exc).__name__})"
        elif isinstance(exc, httpx.TimeoutException):
            detail = f"timeout ({type(exc).__name__})"
        else:
            detail = f"connection_error ({type(exc).__name__})"

    node.probe_status = new_status
    node.last_probe_at = now
    if dns_ok is not None:
        node.dns_resolved = dns_ok
    if ssl_days is not None:
        node.ssl_expiry_days = ssl_days
    if new_status == "HEALTHY":
        node.last_seen_at = now
        node.last_success_probe_at = now
    else:
        node.last_failure_probe_at = now

    # Compute rolling uptime % from recent probe metrics
    recent_avails = list(
        db.scalars(
            select(Metric.availability)
            .where(Metric.node_id == node.id, Metric.source == "probe", Metric.availability.is_not(None))
            .order_by(desc(Metric.recorded_at))
            .limit(49)
        ).all()
    )
    all_avails = [availability] + [float(a) for a in recent_avails]
    node.uptime_percent = round(sum(all_avails) / len(all_avails), 2)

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
        http_status=http_status,
        ssl_expiry_days=ssl_days,
        dns_ok=dns_ok,
        availability=availability,
        metric_availability={
            "cpu": False,
            "memory": False,
            "disk": False,
            "network": False,
            "latency": True,
            "error_rate": True,
            "availability": True,
        },
        source="probe",
        container_restarts=0,
        container_health={"probe": {"status": new_status, "detail": detail}},
        is_simulated=node.is_simulated,
        recorded_at=now,
    )
    db.add(metric)
    db.commit()
    db.refresh(node)

    payload = {
        "node_id": str(node.id),
        "node_name": node.name,
        "cloud_provider": node.cloud_provider,
        "probe_status": new_status,
        "app_state": node.app_state,
        "telemetry_status": node.telemetry_status,
        "http_status": http_status,
        "latency_ms": latency_ms,
        "dns_ok": dns_ok,
        "ssl_expiry_days": ssl_days,
        "uptime_percent": node.uptime_percent,
        "consecutive_failures": node.consecutive_failures,
        "last_success_probe_at": node.last_success_probe_at.isoformat() if node.last_success_probe_at else None,
        "last_failure_probe_at": node.last_failure_probe_at.isoformat() if node.last_failure_probe_at else None,
        "detail": detail,
        "source": "probe",
    }
    await ws_manager.broadcast({"event": "probe_updated", "data": payload}, owner_id=node.owner_id)
    return payload


async def probe_all_render_services() -> None:
    """Scheduled job: independently probe all active services whose configured interval has elapsed."""
    db = SessionLocal()
    now = datetime.now(timezone.utc)
    try:
        nodes = list(
            db.scalars(
                select(Node).where(
                    Node.is_paused.is_(False),
                    Node.monitoring_method.in_(["agentless", "both"]),
                )
            ).all()
        )
        async with httpx.AsyncClient(follow_redirects=False) as client:
            for node in nodes:
                if not node.health_url:
                    derived = derive_health_url(node.service_url, node.hostname, node.cloud_provider)
                    if derived:
                        node.health_url = derived
                        db.commit()
                if not node.health_url:
                    continue
                last_p = _ensure_utc(node.last_probe_at)
                if last_p is not None and (now - last_p).total_seconds() < max(5, node.probe_interval_seconds - 1):
                    continue
                try:
                    res = await probe_node(db, node, http_client=client, check_tls_dns=True)
                    logger.info("Probe result: %s", res)
                    if res.get("probe_status") in {"DEGRADED", "UNHEALTHY", "UNREACHABLE", "OFFLINE"}:
                        event, _, _, incident_id, incident_created = analyze_node_metrics(db, node)
                        if event.is_anomaly:
                            await ws_manager.broadcast(
                                {
                                    "event": "anomaly_detected",
                                    "node_id": str(node.id),
                                    "node_name": node.name,
                                    "severity": event.severity,
                                    "incident_created": incident_created,
                                    "incident_id": str(incident_id) if incident_id else None,
                                },
                                owner_id=node.owner_id,
                            )
                except Exception:
                    logger.exception("Error probing node %s", node.name)

        # Check for nodes whose internal telemetry agent stopped reporting
        agent_nodes = list(
            db.scalars(
                select(Node).where(Node.last_telemetry_at.is_not(None), Node.is_paused.is_(False))
            ).all()
        )
        for node in agent_nodes:
            if node.telemetry_status == "STALE":
                await ws_manager.broadcast(
                    {
                        "event": "telemetry_stale",
                        "node_id": str(node.id),
                        "node_name": node.name,
                        "last_telemetry_at": node.last_telemetry_at.isoformat() if node.last_telemetry_at else None,
                    },
                    owner_id=node.owner_id,
                )
    finally:
        db.close()

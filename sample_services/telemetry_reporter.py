"""Embedded container-level telemetry reporter for Render sample services.

Collects container-level CPU, memory (cgroup when on Linux/Render, psutil fallback),
uptime, request latency, and error rate, and posts to:
  POST {BACKEND_URL}/api/v1/nodes/{NODE_ID}/metrics
with per-node X-Node-Key authentication.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import time
from typing import Any

import httpx
import psutil
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("cloudsentry.embedded_telemetry")


class ServiceMetricsTracker:
    """In-memory request latency and error-rate tracker for a sample service."""

    def __init__(self) -> None:
        self.started_at = time.monotonic()
        self.total_requests = 0
        self.error_requests = 0
        self.latencies_ms: list[float] = []

    def record(self, status_code: int, latency_ms: float) -> None:
        self.total_requests += 1
        if status_code >= 500:
            self.error_requests += 1
        self.latencies_ms.append(latency_ms)
        if len(self.latencies_ms) > 100:
            self.latencies_ms = self.latencies_ms[-100:]

    def snapshot_and_reset_window(self) -> tuple[float | None, float]:
        if not self.latencies_ms:
            return None, 0.0
        avg_lat = round(sum(self.latencies_ms) / len(self.latencies_ms), 2)
        err_rate = round((self.error_requests / max(1, self.total_requests)) * 100.0, 2)
        self.total_requests = 0
        self.error_requests = 0
        self.latencies_ms.clear()
        return avg_lat, err_rate


class TelemetryMiddleware(BaseHTTPMiddleware):
    """Records per-request latency and 5xx error rate."""

    def __init__(self, app, tracker: ServiceMetricsTracker) -> None:
        super().__init__(app)
        self.tracker = tracker

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        self.tracker.record(response.status_code, elapsed_ms)
        return response


def _read_cgroup_memory_percent() -> float | None:
    """Read container memory utilization from Linux cgroup v2/v1 if available."""
    v2_curr = Path("/sys/fs/cgroup/memory.current")
    v2_max = Path("/sys/fs/cgroup/memory.max")
    try:
        if v2_curr.exists() and v2_max.exists():
            curr = int(v2_curr.read_text().strip())
            max_raw = v2_max.read_text().strip()
            if max_raw != "max" and int(max_raw) > 0:
                return round(min(100.0, (curr / int(max_raw)) * 100.0), 2)
    except Exception:
        pass
    return None


def collect_container_metrics(tracker: ServiceMetricsTracker, service_name: str) -> dict[str, Any]:
    """Collect container-level telemetry sample."""
    cpu_pct = float(psutil.cpu_percent(interval=0.1))
    mem_pct = _read_cgroup_memory_percent()
    if mem_pct is None:
        mem_pct = float(psutil.virtual_memory().percent)

    avg_latency_ms, error_rate = tracker.snapshot_and_reset_window()
    uptime = round(time.monotonic() - tracker.started_at, 2)

    return {
        "cpu_percent": round(min(100.0, max(0.0, cpu_pct)), 2),
        "memory_percent": round(min(100.0, max(0.0, mem_pct)), 2),
        "disk_percent": 0.0,
        "uptime_seconds": uptime,
        "app_latency_ms": avg_latency_ms,
        "error_rate": error_rate,
        "source": "container_agent",
        "container_health": {"service": service_name, "metric_scope": "container-level"},
        "is_simulated": False,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


async def telemetry_loop(tracker: ServiceMetricsTracker, service_name: str) -> None:
    """Periodically post container-level telemetry to CloudSentry backend."""
    backend_url = os.getenv("BACKEND_URL", "").rstrip("/")
    node_id = os.getenv("NODE_ID", "").strip()
    node_key = os.getenv("NODE_API_KEY", "").strip()
    interval = float(os.getenv("TELEMETRY_INTERVAL_SECONDS", "15"))

    if not (backend_url and node_id and node_key):
        logger.info("Embedded telemetry disabled for %s (BACKEND_URL/NODE_ID/NODE_API_KEY not all set)", service_name)
        return

    url = f"{backend_url}/api/v1/nodes/{node_id}/metrics"
    async with httpx.AsyncClient(timeout=5.0) as client:
        while True:
            try:
                payload = collect_container_metrics(tracker, service_name)
                resp = await client.post(url, json=payload, headers={"X-Node-Key": node_key})
                resp.raise_for_status()
            except Exception as exc:
                logger.warning("Telemetry post failed for %s: %s", service_name, exc)
            await asyncio.sleep(interval)

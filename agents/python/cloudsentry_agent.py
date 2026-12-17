"""Reusable CloudSentry AI Python Telemetry Agent & FastAPI Middleware.

Supports two integration modes for Render / Linux / Docker Python applications:
1. Embedded FastAPI middleware + background telemetry loop:
   from cloudsentry_agent import attach_cloudsentry
   attach_cloudsentry(app, service_name="orders-service")
2. Standalone CLI process:
   python cloudsentry_agent.py --backend-url https://... --node-id <uuid> --node-key <key>

Collects container/process-level metrics (CPU, cgroup/psutil memory, disk where accessible,
process uptime, request count, average response time, HTTP error rate, and health status)
and posts over HTTPS with X-Node-Key authentication and safe exponential-backoff retries.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sys
import time
from typing import Any

import httpx
import psutil

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("cloudsentry.python_agent")


class ServiceTelemetryTracker:
    """Tracks process uptime, request count, latency, and HTTP 5xx error rate."""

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
        if len(self.latencies_ms) > 200:
            self.latencies_ms = self.latencies_ms[-200:]

    def snapshot_and_reset(self) -> tuple[int, float | None, float]:
        count = self.total_requests
        if not self.latencies_ms:
            self.total_requests = 0
            self.error_requests = 0
            return 0, None, 0.0
        avg_lat = round(sum(self.latencies_ms) / len(self.latencies_ms), 2)
        err_rate = round((self.error_requests / max(1, count)) * 100.0, 2)
        self.total_requests = 0
        self.error_requests = 0
        self.latencies_ms.clear()
        return count, avg_lat, err_rate


def read_cgroup_memory_percent() -> float | None:
    """Read container-level memory % from Linux cgroup v2 or v1 if available."""
    # cgroup v2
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

    # cgroup v1
    v1_curr = Path("/sys/fs/cgroup/memory/memory.usage_in_bytes")
    v1_max = Path("/sys/fs/cgroup/memory/memory.limit_in_bytes")
    try:
        if v1_curr.exists() and v1_max.exists():
            curr = int(v1_curr.read_text().strip())
            limit = int(v1_max.read_text().strip())
            if 0 < limit < (1 << 60):
                return round(min(100.0, (curr / limit) * 100.0), 2)
    except Exception:
        pass
    return None


def read_disk_percent() -> tuple[float, bool]:
    """Read disk usage % where accessible."""
    try:
        return round(float(psutil.disk_usage(os.path.abspath(os.sep)).percent), 2), True
    except Exception:
        return 0.0, False


def collect_docker_summary() -> tuple[int, dict[str, Any] | None]:
    """Optional Docker container health summary if Docker SDK & socket are available."""
    try:
        import docker  # type: ignore

        client = docker.from_env()
        client.ping()
        containers = client.containers.list(all=True)
        restarts = 0
        summary: dict[str, Any] = {}
        for c in containers:
            rc = int((c.attrs or {}).get("RestartCount", 0))
            restarts += rc
            summary[c.name] = {"status": c.status, "restarts": rc}
        return restarts, summary
    except Exception:
        return 0, None


def collect_sample(
    probe_url: str | None = None,
    tracker: ServiceTelemetryTracker | None = None,
    service_name: str = "python-service",
) -> dict[str, Any]:
    """Collect container/process-level telemetry payload."""
    cpu = float(psutil.cpu_percent(interval=0.2))
    mem = read_cgroup_memory_percent()
    mem_scope = "cgroup"
    if mem is None:
        mem = float(psutil.virtual_memory().percent)
        mem_scope = "psutil_process_host"
    disk, disk_ok = read_disk_percent()
    net = psutil.net_io_counters()
    uptime = (
        round(time.monotonic() - tracker.started_at, 2)
        if tracker is not None
        else round(time.time() - psutil.boot_time(), 2)
    )
    restarts, containers = collect_docker_summary()

    request_count = 0
    app_latency_ms: float | None = None
    error_rate = 0.0
    if tracker is not None:
        request_count, app_latency_ms, error_rate = tracker.snapshot_and_reset()
    elif probe_url:
        t0 = time.perf_counter()
        try:
            r = httpx.get(probe_url, timeout=5.0)
            app_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            request_count = 1
            if r.status_code >= 500:
                error_rate = 100.0
        except Exception:
            app_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            request_count = 1
            error_rate = 100.0

    health_status = "degraded" if error_rate >= 20.0 else "healthy"
    container_health = containers or {
        service_name: {"status": health_status, "metric_scope": mem_scope}
    }

    return {
        "cpu_percent": round(min(100.0, max(0.0, cpu)), 2),
        "memory_percent": round(min(100.0, max(0.0, mem)), 2),
        "disk_percent": disk,
        "net_rx_bytes": float(net.bytes_recv) if net else 0.0,
        "net_tx_bytes": float(net.bytes_sent) if net else 0.0,
        "uptime_seconds": uptime,
        "app_latency_ms": app_latency_ms,
        "error_rate": error_rate,
        "request_count": request_count,
        "container_restarts": restarts,
        "container_health": container_health,
        "metric_availability": {
            "cpu": True,
            "memory": True,
            "disk": disk_ok,
            "network": net is not None,
            "latency": app_latency_ms is not None,
            "error_rate": True,
            "containers": containers is not None,
        },
        "source": "container_agent",
        "is_simulated": False,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


def post_sample_with_retry(
    url: str,
    node_key: str,
    payload: dict[str, Any],
    max_retries: int = 3,
    timeout: float = 10.0,
) -> bool:
    """Synchronously POST telemetry over HTTPS with exponential-backoff retry."""
    delay = 1.0
    for attempt in range(1, max_retries + 1):
        try:
            resp = httpx.post(url, json=payload, headers={"X-Node-Key": node_key}, timeout=timeout)
            resp.raise_for_status()
            return True
        except Exception as exc:
            logger.warning("Telemetry send attempt %d/%d failed: %s", attempt, max_retries, exc)
            if attempt < max_retries:
                time.sleep(delay)
                delay *= 2
    return False


async def async_post_sample_with_retry(
    client: httpx.AsyncClient,
    url: str,
    node_key: str,
    payload: dict[str, Any],
    max_retries: int = 3,
) -> bool:
    """Asynchronously POST telemetry over HTTPS with exponential-backoff retry."""
    delay = 1.0
    for attempt in range(1, max_retries + 1):
        try:
            resp = await client.post(url, json=payload, headers={"X-Node-Key": node_key})
            resp.raise_for_status()
            return True
        except Exception as exc:
            logger.warning("Async telemetry attempt %d/%d failed: %s", attempt, max_retries, exc)
            if attempt < max_retries:
                await asyncio.sleep(delay)
                delay *= 2
    return False


def attach_cloudsentry(
    app: Any,
    service_name: str = "render-python-app",
    interval_seconds: float | None = None,
) -> ServiceTelemetryTracker:
    """Attach CloudSentryMiddleware and background telemetry loop to any FastAPI app.

    Reads CLOUDSENTRY_BACKEND_URL (or BACKEND_URL), CLOUDSENTRY_NODE_ID (or NODE_ID),
    and CLOUDSENTRY_NODE_KEY (or NODE_API_KEY) from environment variables.
    """
    from starlette.middleware.base import BaseHTTPMiddleware

    tracker = ServiceTelemetryTracker()

    class CloudSentryMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            t0 = time.perf_counter()
            try:
                response = await call_next(request)
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
                tracker.record(response.status_code, elapsed_ms)
                return response
            except Exception:
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
                tracker.record(500, elapsed_ms)
                raise

    app.add_middleware(CloudSentryMiddleware)

    backend_url = (os.getenv("CLOUDSENTRY_BACKEND_URL") or os.getenv("BACKEND_URL") or "").rstrip("/")
    node_id = (os.getenv("CLOUDSENTRY_NODE_ID") or os.getenv("NODE_ID") or "").strip()
    node_key = (os.getenv("CLOUDSENTRY_NODE_KEY") or os.getenv("NODE_API_KEY") or "").strip()
    interval = interval_seconds or float(os.getenv("TELEMETRY_INTERVAL_SECONDS", "20"))

    async def _loop() -> None:
        if not (backend_url and node_id and node_key):
            logger.info("CloudSentry agent inactive for %s (missing BACKEND_URL/NODE_ID/NODE_API_KEY)", service_name)
            return
        url = f"{backend_url}/api/v1/nodes/{node_id}/metrics"
        async with httpx.AsyncClient(timeout=10.0) as client:
            while True:
                payload = collect_sample(tracker=tracker, service_name=service_name)
                await async_post_sample_with_retry(client, url, node_key, payload)
                await asyncio.sleep(interval)

    @app.on_event("startup")
    async def _start_cloudsentry_loop() -> None:
        asyncio.create_task(_loop())

    return tracker


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudSentry AI Reusable Python Telemetry Agent")
    parser.add_argument("--backend-url", default=os.getenv("BACKEND_URL", "https://cloud1st.onrender.com"))
    parser.add_argument("--node-id", default=os.getenv("NODE_ID", ""))
    parser.add_argument("--node-key", default=os.getenv("NODE_API_KEY", ""))
    parser.add_argument("--probe-url", default=os.getenv("PROBE_URL", ""))
    parser.add_argument("--service-name", default=os.getenv("SERVICE_NAME", "python-service"))
    parser.add_argument("--interval", type=float, default=float(os.getenv("AGENT_INTERVAL", "20")))
    parser.add_argument("--count", type=int, default=0)
    args = parser.parse_args()

    if not (args.node_id and args.node_key):
        logger.error("NODE_ID and NODE_API_KEY are required")
        return 1

    url = f"{args.backend_url.rstrip('/')}/api/v1/nodes/{args.node_id}/metrics"
    sent = 0
    while True:
        payload = collect_sample(probe_url=args.probe_url or None, service_name=args.service_name)
        ok = post_sample_with_retry(url, args.node_key, payload)
        if ok:
            sent += 1
            logger.info(
                "Sent metric #%d cpu=%.1f%% mem=%.1f%% disk=%.1f%%",
                sent,
                payload["cpu_percent"],
                payload["memory_percent"],
                payload["disk_percent"],
            )
        if args.count > 0 and sent >= args.count:
            break
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())

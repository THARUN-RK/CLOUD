"""Universal CloudSentry AI Python / Linux / Docker Monitoring Agent.

Supports Linux servers, Python apps, and Docker containers (when /var/run/docker.sock
is readable). Sends authenticated telemetry to POST /api/v1/nodes/{NODE_ID}/metrics.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import logging
import os
import sys
import time
from typing import Any

import httpx
import psutil

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("cloudsentry.universal_agent")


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


def collect_sample(probe_url: str | None) -> dict[str, Any]:
    cpu = float(psutil.cpu_percent(interval=0.2))
    mem = float(psutil.virtual_memory().percent)
    disk = float(psutil.disk_usage(os.path.abspath(os.sep)).percent)
    net = psutil.net_io_counters()
    uptime = round(time.time() - psutil.boot_time(), 2)
    restarts, containers = collect_docker_summary()

    app_latency_ms: float | None = None
    error_rate = 0.0
    if probe_url:
        t0 = time.perf_counter()
        try:
            r = httpx.get(probe_url, timeout=5.0)
            app_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            if r.status_code >= 500:
                error_rate = 100.0
        except Exception:
            app_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            error_rate = 100.0

    return {
        "cpu_percent": round(cpu, 2),
        "memory_percent": round(mem, 2),
        "disk_percent": round(disk, 2),
        "net_rx_bytes": float(net.bytes_recv),
        "net_tx_bytes": float(net.bytes_sent),
        "uptime_seconds": uptime,
        "app_latency_ms": app_latency_ms,
        "error_rate": error_rate,
        "container_restarts": restarts,
        "container_health": containers,
        "metric_availability": {
            "cpu": True,
            "memory": True,
            "disk": True,
            "network": True,
            "latency": app_latency_ms is not None,
            "error_rate": True,
            "containers": containers is not None,
        },
        "source": "universal_python_agent",
        "is_simulated": False,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudSentry AI Universal Python/Linux/Docker Agent")
    parser.add_argument("--backend-url", default=os.getenv("BACKEND_URL", "https://cloud1st.onrender.com"))
    parser.add_argument("--node-id", default=os.getenv("NODE_ID", ""))
    parser.add_argument("--node-key", default=os.getenv("NODE_API_KEY", ""))
    parser.add_argument("--probe-url", default=os.getenv("PROBE_URL", ""))
    parser.add_argument("--interval", type=float, default=float(os.getenv("AGENT_INTERVAL", "15")))
    parser.add_argument("--count", type=int, default=0)
    args = parser.parse_args()

    if not (args.node_id and args.node_key):
        logger.error("NODE_ID and NODE_API_KEY are required")
        return 1

    url = f"{args.backend_url.rstrip('/')}/api/v1/nodes/{args.node_id}/metrics"
    sent = 0
    while True:
        payload = collect_sample(args.probe_url or None)
        try:
            resp = httpx.post(url, json=payload, headers={"X-Node-Key": args.node_key}, timeout=10.0)
            resp.raise_for_status()
            sent += 1
            logger.info("Sent metric #%d cpu=%.1f%% mem=%.1f%% disk=%.1f%%", sent, payload["cpu_percent"], payload["memory_percent"], payload["disk_percent"])
        except Exception as exc:
            logger.error("Failed to send telemetry: %s", exc)
        if args.count > 0 and sent >= args.count:
            break
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""CloudSentry AI Telemetry Agent.

Collects real host metrics (psutil), container health (Docker SDK when available),
and application response time (HTTP probe), then posts to the CloudSentry backend
using per-node API key authentication.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import logging
import os
import sys
import time
from typing import Any

import psutil
import requests

try:
    import docker
except ImportError:  # pragma: no cover
    docker = None

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("cloudsentry.agent")


def collect_container_health() -> tuple[int, dict[str, Any]]:
    """Inspect Docker containers if Docker daemon is reachable."""
    if docker is None:
        return 0, {"docker_sdk": "not_installed"}
    try:
        client = docker.from_env()
        client.ping()
        containers = client.containers.list(all=True)
        total_restarts = 0
        health_map: dict[str, Any] = {}
        for c in containers:
            attrs = c.attrs or {}
            restart_count = int(attrs.get("RestartCount", 0))
            total_restarts += restart_count
            state = attrs.get("State", {})
            health = state.get("Health", {}).get("Status") or state.get("Status", "unknown")
            health_map[c.name] = {
                "status": c.status,
                "health": health,
                "restarts": restart_count,
            }
        return total_restarts, health_map
    except Exception as exc:
        return 0, {"docker_daemon": f"unavailable ({type(exc).__name__})"}


def probe_app_latency(probe_url: str | None) -> tuple[float | None, str]:
    """Measure HTTP response time of the target sample service."""
    if not probe_url:
        return None, "not_configured"
    start = time.perf_counter()
    try:
        resp = requests.get(probe_url, timeout=3.0)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        if resp.status_code < 400:
            return elapsed_ms, "healthy"
        return elapsed_ms, f"http_{resp.status_code}"
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return elapsed_ms, f"unreachable ({type(exc).__name__})"


def collect_telemetry(probe_url: str | None) -> dict[str, Any]:
    """Collect one real telemetry sample from the host and sample service."""
    cpu_percent = float(psutil.cpu_percent(interval=0.2))
    mem_percent = float(psutil.virtual_memory().percent)
    disk_path = os.path.abspath(os.sep)
    disk_percent = float(psutil.disk_usage(disk_path).percent)
    net = psutil.net_io_counters()
    uptime_seconds = round(time.time() - psutil.boot_time(), 2)

    container_restarts, container_health = collect_container_health()
    app_latency_ms, probe_status = probe_app_latency(probe_url)
    if probe_url:
        container_health["http_probe"] = {"url": probe_url, "status": probe_status}

    return {
        "cpu_percent": cpu_percent,
        "memory_percent": mem_percent,
        "disk_percent": disk_percent,
        "net_rx_bytes": float(net.bytes_recv),
        "net_tx_bytes": float(net.bytes_sent),
        "uptime_seconds": uptime_seconds,
        "app_latency_ms": app_latency_ms,
        "container_restarts": container_restarts,
        "container_health": container_health,
        "is_simulated": False,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


def post_telemetry(backend_url: str, node_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    url = f"{backend_url.rstrip('/')}/api/v1/metrics/ingest"
    resp = requests.post(
        url,
        json=payload,
        headers={"X-Node-Key": node_key},
        timeout=5.0,
    )
    resp.raise_for_status()
    return resp.json()


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudSentry AI Telemetry Agent")
    parser.add_argument("--backend-url", default=os.getenv("BACKEND_URL", "http://127.0.0.1:8002"))
    parser.add_argument("--node-key", default=os.getenv("NODE_API_KEY", ""))
    parser.add_argument("--probe-url", default=os.getenv("PROBE_URL", "http://127.0.0.1:8102/health/deep"))
    parser.add_argument("--interval", type=float, default=float(os.getenv("AGENT_INTERVAL", "5")))
    parser.add_argument("--count", type=int, default=0, help="Number of samples to send (0 = run forever)")
    args = parser.parse_args()

    if not args.node_key:
        logger.error("NODE_API_KEY / --node-key is required")
        return 1

    sent = 0
    while True:
        sample = collect_telemetry(args.probe_url)
        try:
            saved = post_telemetry(args.backend_url, args.node_key, sample)
            sent += 1
            logger.info(
                "Sent metric id=%s cpu=%.1f%% mem=%.1f%% disk=%.1f%% latency=%sms",
                saved.get("id"),
                sample["cpu_percent"],
                sample["memory_percent"],
                sample["disk_percent"],
                sample["app_latency_ms"],
            )
        except Exception as exc:
            logger.error("Failed to ingest telemetry: %s", exc)

        if args.count > 0 and sent >= args.count:
            break
        time.sleep(args.interval)

    return 0


if __name__ == "__main__":
    sys.exit(main())

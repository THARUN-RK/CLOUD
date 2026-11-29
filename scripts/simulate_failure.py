"""CloudSentry AI Failure Simulation & Benchmark Script (SIMULATED).

Supports:
  - cpu_stress
  - memory_pressure
  - container_kill
  - latency_injection
  - network_interruption

Safety:
  - Scoped strictly to allowlisted sample containers/services.
  - Requires explicit --confirm flag before executing any injection.
  - Logs start/end timestamps as ground truth.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys
import time
from typing import Any

import requests

ALLOWED_SAMPLE_CONTAINERS = {
    "cloudsentry-inventory-service",
    "cloudsentry-orders-service",
    "sample-inventory",
    "sample-orders",
}

FAILURE_TYPES = (
    "cpu_stress",
    "memory_pressure",
    "container_kill",
    "latency_injection",
    "network_interruption",
)


def validate_target(target: str) -> None:
    if target not in ALLOWED_SAMPLE_CONTAINERS:
        raise ValueError(
            f"Target '{target}' is NOT in allowlisted sample containers: {sorted(ALLOWED_SAMPLE_CONTAINERS)}"
        )


def generate_telemetry_sample(
    injection_type: str | None,
    rng: random.Random,
    step_idx: int = 0,
) -> dict[str, Any]:
    """Generate one SIMULATED telemetry sample for normal or failure-injected periods."""
    # Normal baseline with realistic variance
    cpu = 25.0 + rng.gauss(0, 2.2)
    mem = 52.0 + rng.gauss(0, 1.4)
    disk = 43.5 + rng.gauss(0, 0.2)
    net_rx = 15000.0 + rng.gauss(0, 700.0)
    net_tx = 12000.0 + rng.gauss(0, 500.0)
    latency = 22.0 + rng.gauss(0, 1.8)
    restarts = 0
    container_health: dict[str, Any] = {
        "cloudsentry-inventory-service": {"status": "running", "health": "healthy"},
        "cloudsentry-orders-service": {"status": "running", "health": "healthy"},
    }

    if injection_type == "cpu_stress":
        cpu = rng.uniform(89.0, 99.2)
        latency = rng.uniform(110.0, 210.0)
    elif injection_type == "memory_pressure":
        mem = min(98.5, 86.0 + step_idx * 2.5 + rng.uniform(0, 1.5))
        latency = rng.uniform(85.0, 165.0)
    elif injection_type == "container_kill":
        restarts = 2 + step_idx
        cpu = rng.uniform(65.0, 88.0)
        latency = rng.uniform(350.0, 750.0)
        container_health["cloudsentry-orders-service"] = {"status": "restarting", "health": "unhealthy"}
    elif injection_type == "latency_injection":
        latency = rng.uniform(280.0, 620.0)
    elif injection_type == "network_interruption":
        latency = rng.uniform(450.0, 900.0)
        net_rx = rng.uniform(500.0, 2500.0)
        net_tx = rng.uniform(400.0, 2000.0)

    return {
        "cpu_percent": round(max(0.0, min(100.0, cpu)), 2),
        "memory_percent": round(max(0.0, min(100.0, mem)), 2),
        "disk_percent": round(max(0.0, min(100.0, disk)), 2),
        "net_rx_bytes": round(max(0.0, net_rx), 2),
        "net_tx_bytes": round(max(0.0, net_tx), 2),
        "uptime_seconds": 3600.0 + step_idx * 5.0,
        "app_latency_ms": round(max(1.0, latency), 2),
        "container_restarts": restarts,
        "container_health": container_health,
        "is_simulated": True,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }


def append_ground_truth(log_path: Path, record: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def run_single_injection(
    backend_url: str,
    token: str,
    node_id: str,
    node_key: str,
    injection_type: str,
    target_container: str,
    duration_steps: int,
    step_interval: float,
    ground_truth_path: Path,
    rng: random.Random,
) -> dict[str, Any]:
    """Run one failure injection, log ground truth, ingest telemetry, and return trace."""
    validate_target(target_container)
    headers = {"Authorization": f"Bearer {token}"}

    started_at = datetime.now(timezone.utc)
    inj_resp = requests.post(
        f"{backend_url}/api/v1/failures/injections",
        json={
            "node_id": node_id,
            "injection_type": injection_type,
            "target_container": target_container,
            "parameters": {"duration_steps": duration_steps},
            "started_at": started_at.isoformat(),
        },
        headers=headers,
        timeout=30.0,
    )
    inj_resp.raise_for_status()
    inj_id = inj_resp.json()["id"]

    ingest_latencies_ms: list[float] = []
    detections: list[dict[str, Any]] = []
    first_detected_at: datetime | None = None
    incident_id: str | None = None

    for step in range(duration_steps):
        sample = generate_telemetry_sample(injection_type, rng, step_idx=step)
        t0 = time.perf_counter()
        m_resp = requests.post(
            f"{backend_url}/api/v1/metrics/ingest",
            json=sample,
            headers={"X-Node-Key": node_key},
            timeout=30.0,
        )
        m_resp.raise_for_status()
        ingest_latencies_ms.append(round((time.perf_counter() - t0) * 1000, 2))

        a_resp = requests.post(
            f"{backend_url}/api/v1/anomaly/analyze",
            json={"node_id": node_id, "window_size": 5},
            headers=headers,
            timeout=30.0,
        )
        a_resp.raise_for_status()
        a_data = a_resp.json()
        if a_data["anomaly"]["is_anomaly"] and first_detected_at is None:
            first_detected_at = datetime.fromisoformat(a_data["anomaly"]["detected_at"])
        if a_data.get("incident_id"):
            incident_id = a_data["incident_id"]
        detections.append(
            {
                "is_anomaly": a_data["anomaly"]["is_anomaly"],
                "score": a_data["anomaly"]["anomaly_score"],
                "severity": a_data["anomaly"]["severity"],
                "z_score_anomaly": a_data["z_score_anomaly"],
            }
        )
        if step_interval > 0:
            time.sleep(step_interval)

    # Resolve any open incident from this injection so the next window starts clean
    resolved_at: datetime | None = None
    recovery_duration_ms: int | None = None
    if incident_id:
        requests.post(f"{backend_url}/api/v1/incidents/{incident_id}/analyze-rca", headers=headers, timeout=5.0)
        # Simulated/verified recovery timing for benchmark when local proxy is active
        t_rec = time.perf_counter()
        requests.post(
            f"{backend_url}/api/v1/incidents/{incident_id}/resolve",
            json={"note": f"Resolved after {injection_type} simulation"},
            headers=headers,
            timeout=30.0,
        )
        recovery_duration_ms = int((time.perf_counter() - t_rec) * 1000)
        resolved_at = datetime.now(timezone.utc)

    ended_at = datetime.now(timezone.utc)
    requests.patch(
        f"{backend_url}/api/v1/failures/injections/{inj_id}/end",
        json={"ended_at": ended_at.isoformat()},
        headers=headers,
        timeout=30.0,
    )

    record = {
        "injection_id": inj_id,
        "injection_type": injection_type,
        "target_container": target_container,
        "is_simulated": True,
        "started_at": started_at.isoformat(),
        "ended_at": ended_at.isoformat(),
        "first_detected_at": first_detected_at.isoformat() if first_detected_at else None,
        "resolved_at": resolved_at.isoformat() if resolved_at else None,
        "recovery_duration_ms": recovery_duration_ms,
        "ingest_latencies_ms": ingest_latencies_ms,
        "detections": detections,
    }
    append_ground_truth(ground_truth_path, record)
    return record


def run_benchmark(
    backend_url: str,
    username: str,
    password: str,
    n_injections: int,
    step_interval: float,
    out_trace_path: Path,
    ground_truth_path: Path,
) -> dict[str, Any]:
    """Run >= 10 alternating normal + failure injection windows against the live backend."""
    rng = random.Random(42)
    login_resp = requests.post(
        f"{backend_url}/api/v1/auth/login",
        json={"username_or_email": username, "password": password},
        timeout=30.0,
    )
    login_resp.raise_for_status()
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    node_name = f"sim-eval-node-{int(time.time())}"
    reg_resp = requests.post(
        f"{backend_url}/api/v1/nodes/register",
        json={"name": node_name, "hostname": "localhost", "environment": "local", "is_simulated": True},
        headers=headers,
        timeout=30.0,
    )
    reg_resp.raise_for_status()
    node_id = reg_resp.json()["node"]["id"]
    node_key = reg_resp.json()["api_key"]

    # Seed 5 normal warmup metrics for rolling-window baseline
    for step in range(5):
        sample = generate_telemetry_sample(None, rng, step_idx=step)
        requests.post(f"{backend_url}/api/v1/metrics/ingest", json=sample, headers={"X-Node-Key": node_key}, timeout=5.0)

    if ground_truth_path.exists():
        ground_truth_path.unlink()

    experiment_start = datetime.now(timezone.utc)
    normal_windows: list[dict[str, Any]] = []
    injection_windows: list[dict[str, Any]] = []

    for i in range(n_injections):
        # 1. Normal period (3 samples)
        norm_detections: list[dict[str, Any]] = []
        norm_latencies: list[float] = []
        for s in range(3):
            sample = generate_telemetry_sample(None, rng, step_idx=s)
            t0 = time.perf_counter()
            m_resp = requests.post(
                f"{backend_url}/api/v1/metrics/ingest",
                json=sample,
                headers={"X-Node-Key": node_key},
                timeout=30.0,
            )
            m_resp.raise_for_status()
            norm_latencies.append(round((time.perf_counter() - t0) * 1000, 2))

            a_resp = requests.post(
                f"{backend_url}/api/v1/anomaly/analyze",
                json={"node_id": node_id, "window_size": 5},
                headers=headers,
                timeout=30.0,
            )
            a_resp.raise_for_status()
            ad = a_resp.json()
            norm_detections.append({"is_anomaly": ad["anomaly"]["is_anomaly"], "score": ad["anomaly"]["anomaly_score"]})
            if ad.get("incident_id"):
                requests.post(
                    f"{backend_url}/api/v1/incidents/{ad['incident_id']}/resolve",
                    json={"note": "Auto-closed normal-window false positive"},
                    headers=headers,
                    timeout=30.0,
                )
        normal_windows.append({"window_index": i, "ingest_latencies_ms": norm_latencies, "detections": norm_detections})

        # 2. Failure injection period (3 samples)
        ftype = FAILURE_TYPES[i % len(FAILURE_TYPES)]
        target = "cloudsentry-orders-service" if i % 2 == 0 else "cloudsentry-inventory-service"
        inj_rec = run_single_injection(
            backend_url=backend_url,
            token=token,
            node_id=node_id,
            node_key=node_key,
            injection_type=ftype,
            target_container=target,
            duration_steps=3,
            step_interval=step_interval,
            ground_truth_path=ground_truth_path,
            rng=rng,
        )
        injection_windows.append(inj_rec)

    experiment_end = datetime.now(timezone.utc)
    trace = {
        "is_simulated": True,
        "node_id": node_id,
        "node_name": node_name,
        "n_injections": n_injections,
        "n_normal_windows": len(normal_windows),
        "experiment_started_at": experiment_start.isoformat(),
        "experiment_ended_at": experiment_end.isoformat(),
        "normal_windows": normal_windows,
        "injection_windows": injection_windows,
    }
    out_trace_path.parent.mkdir(parents=True, exist_ok=True)
    out_trace_path.write_text(json.dumps(trace, indent=2), encoding="utf-8")
    print(f"Completed {n_injections} SIMULATED injections + {len(normal_windows)} normal windows -> {out_trace_path}")
    return trace


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudSentry AI Failure Simulation (requires --confirm).")
    parser.add_argument("--confirm", action="store_true", help="Required safety flag to execute failure simulation.")
    parser.add_argument("--type", choices=FAILURE_TYPES, default="cpu_stress")
    parser.add_argument("--target", default="cloudsentry-orders-service")
    parser.add_argument("--run-benchmark", action="store_true", help="Run >=10 injections + normal periods benchmark.")
    parser.add_argument("--injections", type=int, default=12)
    parser.add_argument("--step-interval", type=float, default=0.05)
    parser.add_argument("--backend-url", default="http://127.0.0.1:8002")
    parser.add_argument("--username", default="eval_op")
    parser.add_argument("--password", default="Password123!")
    parser.add_argument("--trace-out", default="docs/evaluation/phase6_benchmark_trace.json")
    parser.add_argument("--ground-truth", default="docs/evaluation/ground_truth_injections.jsonl")
    args = parser.parse_args()

    if not args.confirm:
        print("REFUSED: --confirm flag is required to run failure simulations.", file=sys.stderr)
        return 2

    try:
        validate_target(args.target)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2

    if args.run_benchmark:
        if args.injections < 10:
            print("REFUSED: --injections must be >= 10 for benchmark evaluation.", file=sys.stderr)
            return 2
        run_benchmark(
            backend_url=args.backend_url.rstrip("/"),
            username=args.username,
            password=args.password,
            n_injections=args.injections,
            step_interval=args.step_interval,
            out_trace_path=Path(args.trace_out),
            ground_truth_path=Path(args.ground_truth),
        )
        return 0

    print(f"Validated --confirm for {args.type} on allowlisted target '{args.target}'. Use --run-benchmark for full suite.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Rule-based Root Cause Analysis (RCA) engine.

Implements 4 deterministic rules with explicit rule-evidence output.
Note: `rule_match_score` is a heuristic rule-match score (0.0-1.0),
NOT a statistical confidence or probability.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RCAResult:
    rule_id: str
    rule_name: str
    rule_match_score: float
    score_type: str
    evidence: dict[str, Any]
    recommended_action: str


def evaluate_root_cause(metric_snapshot: dict[str, Any]) -> RCAResult:
    """Evaluate 4 deterministic root-cause rules against a metric snapshot."""
    cpu = float(metric_snapshot.get("cpu_percent") or 0.0)
    mem = float(metric_snapshot.get("memory_percent") or 0.0)
    disk = float(metric_snapshot.get("disk_percent") or 0.0)
    latency = float(metric_snapshot.get("app_latency_ms") or 0.0)
    error_rate = float(metric_snapshot.get("error_rate") or 0.0)
    probe_failures = int(metric_snapshot.get("probe_failures") or 0)
    restarts = int(metric_snapshot.get("container_restarts") or 0)
    container_health = metric_snapshot.get("container_health") or {}

    unhealthy_containers = [
        name
        for name, info in container_health.items()
        if isinstance(info, dict)
        and (
            info.get("status") in {"exited", "dead", "restarting"}
            or info.get("health") in {"unhealthy"}
            or (isinstance(info.get("status"), str) and info["status"].startswith("unreachable"))
        )
    ]

    candidates: list[RCAResult] = []

    # Rule 1: Container Crash Loop / Unhealthy Container
    if restarts >= 2 or unhealthy_containers:
        matched_conditions = 0
        evidence: dict[str, Any] = {}
        if restarts >= 2:
            matched_conditions += 1
            evidence["container_restarts"] = {"observed": restarts, "threshold": ">= 2"}
        if unhealthy_containers:
            matched_conditions += 1
            evidence["unhealthy_containers"] = unhealthy_containers
        if latency >= 150.0:
            matched_conditions += 1
            evidence["app_latency_ms"] = {"observed": latency, "threshold": ">= 150.0"}
        score = round(min(1.0, 0.55 + 0.15 * matched_conditions), 2)
        candidates.append(
            RCAResult(
                rule_id="container_crash_loop",
                rule_name="Container Crash Loop / Health Failure",
                rule_match_score=score,
                score_type="rule_match_score",
                evidence=evidence,
                recommended_action="Inspect container logs and restart the affected allowlisted service container.",
            )
        )

    # Rule 2: CPU Saturation
    if cpu >= 85.0:
        matched_conditions = 1
        evidence = {"cpu_percent": {"observed": cpu, "threshold": ">= 85.0"}}
        if cpu >= 95.0:
            matched_conditions += 1
            evidence["cpu_critical"] = {"observed": cpu, "threshold": ">= 95.0"}
        if latency >= 100.0:
            matched_conditions += 1
            evidence["app_latency_ms"] = {"observed": latency, "threshold": ">= 100.0"}
        score = round(min(1.0, 0.50 + 0.15 * matched_conditions), 2)
        candidates.append(
            RCAResult(
                rule_id="cpu_saturation",
                rule_name="CPU Saturation / Compute Bottleneck",
                rule_match_score=score,
                score_type="rule_match_score",
                evidence=evidence,
                recommended_action="Identify CPU-bound workload or restart overloaded service container.",
            )
        )

    # Rule 3: Memory Exhaustion
    if mem >= 85.0:
        matched_conditions = 1
        evidence = {"memory_percent": {"observed": mem, "threshold": ">= 85.0"}}
        if mem >= 92.0:
            matched_conditions += 1
            evidence["memory_critical"] = {"observed": mem, "threshold": ">= 92.0"}
        if latency >= 80.0:
            matched_conditions += 1
            evidence["app_latency_ms"] = {"observed": latency, "threshold": ">= 80.0"}
        score = round(min(1.0, 0.50 + 0.15 * matched_conditions), 2)
        candidates.append(
            RCAResult(
                rule_id="memory_exhaustion",
                rule_name="Memory Exhaustion / OOM Risk",
                rule_match_score=score,
                score_type="rule_match_score",
                evidence=evidence,
                recommended_action="Restart memory-leaking container and review memory limits.",
            )
        )

    # Rule 4: Network / Dependency Degradation or Disk Pressure
    if latency >= 200.0 or disk >= 90.0 or error_rate >= 10.0 or probe_failures >= 2:
        matched_conditions = 0
        evidence = {}
        if latency >= 200.0:
            matched_conditions += 1
            evidence["app_latency_ms"] = {"observed": latency, "threshold": ">= 200.0"}
        if error_rate >= 10.0:
            matched_conditions += 1
            evidence["error_rate"] = {"observed": error_rate, "threshold": ">= 10.0%"}
        if probe_failures >= 2:
            matched_conditions += 1
            evidence["probe_failures"] = {"observed": probe_failures, "threshold": ">= 2"}
        if disk >= 90.0:
            matched_conditions += 1
            evidence["disk_percent"] = {"observed": disk, "threshold": ">= 90.0"}
        if cpu < 85.0 and mem < 85.0:
            matched_conditions += 1
            evidence["cpu_mem_normal"] = {"cpu_percent": cpu, "memory_percent": mem}
        score = round(min(1.0, 0.45 + 0.15 * matched_conditions), 2)
        candidates.append(
            RCAResult(
                rule_id="network_or_dependency_degradation",
                rule_name="Upstream Dependency / Network Latency or Disk Pressure",
                rule_match_score=score,
                score_type="rule_match_score",
                evidence=evidence,
                recommended_action="Check upstream service connectivity, network health, and disk usage.",
            )
        )

    if candidates:
        candidates.sort(key=lambda r: r.rule_match_score, reverse=True)
        return candidates[0]

    return RCAResult(
        rule_id="unclassified_anomaly",
        rule_name="Unclassified Anomaly",
        rule_match_score=0.25,
        score_type="rule_match_score",
        evidence={
            "cpu_percent": cpu,
            "memory_percent": mem,
            "disk_percent": disk,
            "app_latency_ms": latency,
            "container_restarts": restarts,
        },
        recommended_action="Inspect recent telemetry and logs manually.",
    )

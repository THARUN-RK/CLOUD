"""Compute system evaluation metrics from Phase 6 failure-injection benchmark trace."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
from typing import Any


def _parse_utc(iso_str: str) -> datetime:
    dt = datetime.fromisoformat(iso_str)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def compute_evaluation(trace: dict[str, Any]) -> dict[str, Any]:
    """Compute Precision, Recall, F1, FPR, MTTD, MTTR, Availability, and Telemetry Latency."""
    tp = fp = tn = fn = 0
    mttd_seconds: list[float] = []
    mttr_seconds: list[float] = []
    all_latencies_ms: list[float] = []
    downtime_seconds = 0.0

    for nw in trace.get("normal_windows", []):
        all_latencies_ms.extend(nw.get("ingest_latencies_ms", []))
        for det in nw.get("detections", []):
            if det.get("is_anomaly"):
                fp += 1
            else:
                tn += 1

    for iw in trace.get("injection_windows", []):
        all_latencies_ms.extend(iw.get("ingest_latencies_ms", []))
        started = _parse_utc(iw["started_at"])
        ended = _parse_utc(iw["ended_at"])
        downtime_seconds += max(0.0, (ended - started).total_seconds())

        if iw.get("first_detected_at"):
            detected_at = _parse_utc(iw["first_detected_at"])
            mttd_seconds.append(max(0.0, (detected_at - started).total_seconds()))
            if iw.get("resolved_at"):
                resolved_at = _parse_utc(iw["resolved_at"])
                mttr_seconds.append(max(0.0, (resolved_at - detected_at).total_seconds()))

        for det in iw.get("detections", []):
            if det.get("is_anomaly"):
                tp += 1
            else:
                fn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    exp_start = _parse_utc(trace["experiment_started_at"])
    exp_end = _parse_utc(trace["experiment_ended_at"])
    total_seconds = max(0.001, (exp_end - exp_start).total_seconds())
    availability = max(0.0, min(1.0, 1.0 - (downtime_seconds / total_seconds)))

    sorted_lat = sorted(all_latencies_ms)
    p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat))) if sorted_lat else 0

    return {
        "is_simulated": bool(trace.get("is_simulated", True)),
        "sample_size": {
            "injections": len(trace.get("injection_windows", [])),
            "normal_windows": len(trace.get("normal_windows", [])),
            "total_scored_samples": tp + fp + tn + fn,
        },
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "mttd_seconds": round(statistics.mean(mttd_seconds), 4) if mttd_seconds else None,
        "mttr_seconds": round(statistics.mean(mttr_seconds), 4) if mttr_seconds else None,
        "availability_percent": round(availability * 100.0, 2),
        "telemetry_latency_mean_ms": round(statistics.mean(all_latencies_ms), 2) if all_latencies_ms else None,
        "telemetry_latency_p95_ms": round(sorted_lat[p95_idx], 2) if sorted_lat else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate CloudSentry AI from Phase 6 benchmark trace.")
    parser.add_argument("--trace", default="docs/evaluation/phase6_benchmark_trace.json")
    parser.add_argument("--out-json", default="docs/evaluation/phase6_system_eval.json")
    parser.add_argument("--out-md", default="docs/evaluation/phase6_evaluation_report.md")
    args = parser.parse_args()

    trace_path = Path(args.trace)
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    results = compute_evaluation(trace)

    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    md = f"""# Phase 6 System Evaluation Report

- **Source Trace**: `{args.trace}` (`is_simulated={results['is_simulated']}`)
- **Sample Size**: {results['sample_size']['injections']} failure injections + {results['sample_size']['normal_windows']} normal windows ({results['sample_size']['total_scored_samples']} scored samples)

## Metrics
| Metric | Value |
|---|---|
| Precision | {results['precision']} |
| Recall | {results['recall']} |
| F1 Score | {results['f1']} |
| False Positive Rate (FPR) | {results['false_positive_rate']} |
| MTTD (mean) | {results['mttd_seconds']} s |
| MTTR (mean) | {results['mttr_seconds']} s |
| Availability (windowed) | {results['availability_percent']}% |
| Telemetry Ingest Latency (mean / p95) | {results['telemetry_latency_mean_ms']} ms / {results['telemetry_latency_p95_ms']} ms |

## Confusion Matrix
- TP={results['confusion_matrix']['tp']}, FP={results['confusion_matrix']['fp']}, TN={results['confusion_matrix']['tn']}, FN={results['confusion_matrix']['fn']}

## Limitations
- Telemetry values during the 12 failure injections and 12 normal windows were `SIMULATED` via `scripts/simulate_failure.py` because Docker daemon is unavailable on this host.
- MTTR reflects API incident RCA + resolution time rather than a live Docker container restart duration.
"""
    Path(args.out_md).write_text(md, encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

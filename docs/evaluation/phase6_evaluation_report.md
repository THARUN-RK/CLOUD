# Phase 6 System Evaluation Report

- **Source Trace**: `docs/evaluation/phase6_benchmark_trace.json` (`is_simulated=True`)
- **Sample Size**: 12 failure injections + 12 normal windows (72 scored samples)

## Metrics
| Metric | Value |
|---|---|
| Precision | 0.5902 |
| Recall | 1.0 |
| F1 Score | 0.7423 |
| False Positive Rate (FPR) | 0.6944 |
| MTTD (mean) | 0.1771 s |
| MTTR (mean) | 0.5992 s |
| Availability (windowed) | 69.18% |
| Telemetry Ingest Latency (mean / p95) | 57.62 ms / 119.53 ms |

## Confusion Matrix
- TP=36, FP=25, TN=11, FN=0

## Limitations
- Telemetry values during the 12 failure injections and 12 normal windows were `SIMULATED` via `scripts/simulate_failure.py` because Docker daemon is unavailable on this host.
- MTTR reflects API incident RCA + resolution time rather than a live Docker container restart duration.

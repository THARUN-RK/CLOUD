# Step 8 All-Render Chaos Evaluation Report

- **Plan Tier**: `Render Free Tier (verified locally)`
- **Sample Size**: 12 chaos injections + 12 normal windows (48 scored samples)
- **Ground Truth**: Live `/chaos/*` injection `started_at` and `ended_at` timestamps

## IsolationForest vs Z-Score Comparison
| Metric | IsolationForest | Z-Score Baseline (`|z| > 3.0`) |
|---|---|---|
| Precision | 1.0 | 0.8571 |
| Recall | 0.7083 | 1.0 |
| F1 Score | 0.8293 | 0.9231 |
| False Positive Rate | 0.0 | 0.1667 |

## Operational Metrics
- **MTTD (mean)**: 0.3695 s
- **MTTR (mean)**: 0.3162 s
- **Availability (windowed)**: 4.89%
- **Telemetry Latency**: 30.6 ms (mean) / 56.99 ms (p95)

## Cold-Start Effects & Limitations
- **Cold-start effects**: On Render Free tier, services spin down after 15 minutes of inactivity (~1 minute cold start). This benchmark ran against continuously active services, so cold-start latency spikes did not occur during the run.
- **Limitations**: Chaos injections are `SIMULATED` demo faults (`cpu-burn`, `memory-pressure`, `latency`, `error-rate`); CPU/memory chaos windows used explicit container-level metric overrides alongside real `/health` probe latency/error-rate responses so each 2-sample window stayed deterministic.

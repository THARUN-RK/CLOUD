# CloudSentry AI — 12-Slide Presentation Outline

1. **Title & Team**: CloudSentry AI — Hybrid Cloud Monitoring, AI Anomaly Detection & Self-Healing.
2. **Problem Statement**: Static thresholds, alert fatigue, slow manual triage, and unsafe raw Docker socket exposure.
3. **Objectives**: Real telemetry, ML anomaly detection, explainable rule-based RCA, policy-gated recovery, honest `REAL` vs `SIMULATED` labelling.
4. **System Architecture**: Agent → FastAPI → PostgreSQL/SQLite → ML/RCA → `docker-socket-proxy` → React UI.
5. **Telemetry & Hybrid Agent**: `psutil` + Docker SDK + dependent microservice HTTP probe (`orders-service` → `inventory-service`), SHA-256 hashed `X-Node-Key`, JWT WebSockets.
6. **AI Anomaly Detection**: 13 rolling-window features, `IsolationForest` vs Z-score baseline on held-out time-ordered split (`F1=0.8559` vs `0.7787`).
7. **Rule-Based Root Cause Analysis**: 4 deterministic rules (`container_crash_loop`, `cpu_saturation`, `memory_exhaustion`, `network_or_dependency_degradation`) with `rule_match_score` and metric evidence.
8. **Safe Self-Healing Architecture**: State machine (`proposed → pending_approval → approved → executing → verified | failed`), allowlist, cooldown, max retries, `docker-socket-proxy`, full `AuditLog`.
9. **Failure Simulation & Evaluation**: `simulate_failure.py --confirm`, 12 injections + 12 normal windows (`Recall=1.0`, `MTTD=0.1771s`, `mean latency=57.62ms`), honest limitations.
10. **Cost Optimization & Hybrid View**: Configurable `pricing.yaml` (`assumed pricing`), idle-resource recommendations (never auto-resize), Local vs AWS (`NOT VERIFIED` locally).
11. **Frontend & Security**: 10-page dark React/TypeScript/Tailwind/Recharts dashboard, RBAC (`admin`/`operator`/`viewer`), login rate limiting, restricted CORS.
12. **Conclusion & Future Work**: Live AWS EC2 verification, OpenTelemetry tracing, online model retraining.

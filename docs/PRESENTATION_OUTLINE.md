# CloudSentry AI — 12-Slide Presentation Outline (All-Render)

1. **Title & Team**: CloudSentry AI — All-Render Hybrid Cloud Monitoring, AI Anomaly Detection & Self-Healing.
2. **Problem Statement**: Static thresholds, Free-tier spin-down false positives, manual triage, and unsafe Docker-socket healing.
3. **Why All-Render + API-Based Restarts**: Replacing local agents and `/var/run/docker.sock` with embedded telemetry, external probing, PostgreSQL model storage, and `RenderApiProvider`.
4. **System Architecture**: Render Static Site (`VITE_API_URL` + `wss://`), FastAPI Web Service, Render PostgreSQL, and 3 dependent Sample Services.
5. **Node Model & Cold-Start-Aware Probing**: `RENDER_API`, `RENDER_SERVICE`, `AWS (NOT VERIFIED)`, APScheduler external `/health` prober distinguishing `SLEEPING/COLD_START` from `UNREACHABLE`.
6. **Safe Chaos Engineering**: Token-protected, capped, auto-expiring `/chaos/*` endpoints (`cpu-burn`, `memory-pressure`, `latency`, `error-rate`, `crash`) logging DB ground truth.
7. **AI Anomaly Detection (Zero Local Disk)**: 16 rolling-window features, `IsolationForest` vs Z-score stored in `ml_model_artifacts` table (`F1=0.8597` vs `0.7787` on held-out split).
8. **Rule-Based Root Cause Analysis**: 4 deterministic rules with metric evidence and `rule_match_score` (never called statistical confidence).
9. **Render-Native Self-Healing**: DB allowlist (`render_service_allowlist`), `proposed → pending_approval → approved → executing → verified | failed`, `POST /v1/services/{id}/restart`, `/health` polling, full `AuditLog`.
10. **External Chaos Evaluation**: 12 live chaos injections + 12 normal windows (`IsolationForest Precision=1.0, FPR=0.0` vs `Z-Score Precision=0.8571, FPR=0.1667`, `MTTD=0.3695s`).
11. **Frontend & Security**: 10-page dark React/TS/Tailwind/Recharts UI, CSV/PDF export, RBAC (`admin`/`operator`/`viewer`), hashed node keys, `RENDER_API_KEY` server-only.
12. **Conclusion, Limitations & Future Work**: AWS remains `NOT VERIFIED`; Render Free-tier 15-min spin-down trade-offs; live Render Blueprint deployment & OpenTelemetry stretch goal.

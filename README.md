# CloudSentry AI — All-Render Hybrid Cloud Monitoring & Self-Healing

> B.E. CSE Final-Year Project

## Abstract
CloudSentry AI is an all-Render observability, AI-driven anomaly detection, rule-based root-cause analysis (RCA), and API-gated self-healing platform. Each microservice embeds a lightweight container-level telemetry reporter (`psutil`/cgroup + latency/error-rate middleware) posting to the FastAPI backend over HTTPS with a per-node hashed API key (`X-Node-Key`). The backend persists telemetry and trained ML models in Render PostgreSQL (zero local disk reliance), runs an external APScheduler `/health` prober that distinguishes `SLEEPING/COLD_START` from real outages, broadcasts live updates over `wss://` WebSockets, diagnoses root causes via 4 deterministic rules, and restarts allowlisted Render services via `RenderApiProvider` (`POST https://api.render.com/v1/services/{serviceId}/restart`).

## Problem Statement
Cloud-hosted microservices suffer from delayed failure detection, noisy static-threshold alerts, spin-down cold-start false positives on free/serverless tiers, manual root-cause triage, and unsafe recovery scripts that rely on host Docker sockets.

## Why Docker-Socket Healing Was Replaced by Render API Restarts
In the initial local prototype, container restarts used `docker-socket-proxy` over `/var/run/docker.sock`. On Render's managed container platform, services do not have access to a host Docker daemon or `/var/run/docker.sock`—nor should a web API ever hold raw container-daemon privileges. CloudSentry AI therefore replaces Docker-socket healing with `RenderApiProvider`, which executes allowlisted restarts via Render's authenticated REST API (`POST https://api.render.com/v1/services/{serviceId}/restart`), followed by `/health` polling verification and full RBAC + audit logging.

## AWS Verification Status
**AWS EC2 telemetry and deployment are `NOT VERIFIED`** in this environment because AWS credentials were not available. See [docs/AWS_DEPLOYMENT_GUIDE.md](docs/AWS_DEPLOYMENT_GUIDE.md) for the untested guide.

## Architecture
See [docs/DIAGRAMS.md](docs/DIAGRAMS.md) for Architecture, DFD, Use Case, Sequence, and 12-table ER diagrams.

## Deployment (All-Render)
Use the [render.yaml](render.yaml) Blueprint and follow [docs/RENDER_DEPLOY_GUIDE.md](docs/RENDER_DEPLOY_GUIDE.md).

### Local Test & Build Commands
```powershell
# Backend tests (30 tests)
cd backend
..\.venv\Scripts\python.exe -m pytest -v

# Frontend production build
cd frontend
npm run build

# Live smoke test
.\.venv\Scripts\python.exe scripts/render_smoke_test.py --backend-url https://<your-backend>.onrender.com
```

## Evaluation Results
- **ML Held-out Time-Ordered Split**: [docs/evaluation/phase3_ml_eval.json](docs/evaluation/phase3_ml_eval.json) (`IsolationForest F1=0.8597` vs `Z-Score F1=0.7787`)
- **All-Render 12-Chaos-Injection Benchmark**: [docs/evaluation/render_step8_eval.json](docs/evaluation/render_step8_eval.json) & [docs/evaluation/render_step8_report.md](docs/evaluation/render_step8_report.md)

## Docs & Deliverables
- [docs/DIAGRAMS.md](docs/DIAGRAMS.md) — Mermaid Architecture, DFD, Use Case, Sequence, ER
- [docs/PRESENTATION_OUTLINE.md](docs/PRESENTATION_OUTLINE.md) — 12-slide presentation outline
- [docs/VERIFICATION_CHECKLIST.md](docs/VERIFICATION_CHECKLIST.md) — "Must prove" evidence & security checklist
- [docs/RENDER_DEPLOY_GUIDE.md](docs/RENDER_DEPLOY_GUIDE.md) — Step-by-step Render Blueprint guide

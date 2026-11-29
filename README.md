# CloudSentry AI — Hybrid Cloud Monitoring & Self-Healing Platform

> B.E. CSE Final-Year Project

## Abstract
CloudSentry AI is a modular hybrid-cloud observability, AI-driven anomaly detection, rule-based root-cause analysis (RCA), and policy-gated self-healing platform. A lightweight Python telemetry agent (`psutil` + Docker SDK + HTTP service probes) streams real host and container metrics over HTTPS using per-node hashed API keys to a FastAPI backend, which persists time-series telemetry in PostgreSQL/SQLite, broadcasts live updates over JWT-authenticated WebSockets, detects anomalies with `IsolationForest` (benchmarked against a Z-score baseline), diagnoses root causes via deterministic rules, and executes allowlisted container recovery through a restricted `docker-socket-proxy`.

## Problem Statement
Modern microservice deployments across local and cloud nodes suffer from delayed failure detection, alert fatigue from static thresholds, manual root-cause triage, and risky ad-hoc recovery scripts that expose raw host/Docker privileges.

## Objectives
1. Collect real-time host, container, and dependent-service probe telemetry via a portable Python agent.
2. Detect multivariate anomalies using `IsolationForest` with rolling-window features and calibrated severity thresholds.
3. Provide transparent, evidence-backed Root Cause Analysis (`rule_match_score`, never mislabelled as statistical confidence).
4. Automate safe, RBAC-gated, allowlisted self-healing with cooldowns, max retries, health verification, and full audit logging.
5. Support hybrid Local + AWS visibility and idle-resource optimization using configurable assumed pricing.

## Existing vs. Proposed System
| Aspect | Existing Threshold Monitoring | CloudSentry AI (Proposed) |
|---|---|---|
| Detection | Static per-metric thresholds | Rolling-window `IsolationForest` + Z-score comparison |
| Triage | Manual log/metric correlation | 4-rule RCA engine with explicit metric evidence |
| Recovery | Manual SSH / raw `docker.sock` | State-machine approval + restricted `docker-socket-proxy` |
| Data Honesty | Often mixed/unlabelled | Explicit `REAL` vs `SIMULATED` badges in DB, API, and UI |

## Architecture
See [docs/DIAGRAMS.md](docs/DIAGRAMS.md) for Architecture, DFD, Use Case, Sequence, and ER diagrams.

## Installation & Configuration
### 1. Environment
Copy `.env.example` to `.env` and set strong secrets (`JWT_SECRET_KEY`, `POSTGRES_PASSWORD`).
```powershell
cp .env.example .env
```

### 2. Backend (Local Python)
```powershell
python -m venv --system-site-packages .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8002
```
OpenAPI Swagger UI: `http://127.0.0.1:8002/docs`

### 3. Docker Compose (PostgreSQL + Backend + Restricted Docker Proxy + Sample Services)
```bash
docker compose up --build
```
*(Note: Docker was not installed on the local development host, so `docker compose up` is provided for containerized environments while local verification ran directly via Python + SQLite.)*

### 4. Frontend
```powershell
cd frontend
npm install
npm run dev
```

## API Summary
- **Auth & RBAC**: `POST /api/v1/auth/register`, `/login` (rate-limited), `/refresh`, `GET /me`, `GET /users`, `PATCH /users/{id}/role`
- **Monitoring**: `POST /api/v1/nodes/register`, `GET /nodes`, `POST /api/v1/metrics/ingest` (`X-Node-Key`), `GET /metrics/latest`, `GET /metrics/history`, `WS /api/v1/ws/metrics`
- **Anomaly Detection**: `POST /api/v1/anomaly/analyze`, `GET /anomaly/history`, `GET /anomaly/statistics`
- **Incidents & RCA**: `GET /api/v1/incidents`, `GET /incidents/{id}`, `POST /incidents/{id}/analyze-rca`, `/acknowledge`, `/resolve`
- **Self-Healing**: `POST /api/v1/recovery/propose`, `/{id}/submit`, `/{id}/approve`, `/{id}/execute`
- **Optimization & Failures**: `GET /api/v1/optimization/hybrid-summary`, `POST /optimization/analyze`, `GET /optimization/pricing`, `POST /api/v1/failures/injections`

## Tests & Evaluation
```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v
```
- ML evaluation: [docs/evaluation/phase3_ml_eval.json](docs/evaluation/phase3_ml_eval.json)
- System benchmark (12 injections + 12 normal windows): [docs/evaluation/phase6_system_eval.json](docs/evaluation/phase6_system_eval.json)

## AWS Deployment Guide
See [docs/AWS_DEPLOYMENT_GUIDE.md](docs/AWS_DEPLOYMENT_GUIDE.md) (**Status: NOT VERIFIED** — no AWS credentials available locally).

## Screenshots
Capture UI screenshots of `http://localhost:5173` after running `scripts/demo_e2e.py` and place them under `docs/screenshots/` (`overview.png`, `live_monitoring.png`, `self_healing.png`, `incidents.png`).

## Future Work
- Live AWS EC2 multi-region verification and CloudWatch/ECS adapter.
- OpenTelemetry trace correlation across dependent microservices.
- Automated online model retraining from verified normal-operation windows.

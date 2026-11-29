# CloudSentry AI — Project Progress

## Current Phase
- **All 9 Phases Complete** (verified locally; Docker daemon & AWS EC2 remain unverified locally due to host environment)

## Phase Status
- [x] Phase 1 — Foundation & Data Layer
- [x] Phase 2 — Monitoring
- [x] Phase 3 — Anomaly Detection
- [x] Phase 4 — Root Cause + Incidents
- [x] Phase 5 — Self-Healing
- [x] Phase 6 — Failure Simulation & Evaluation
- [x] Phase 7 — Optimization & Hybrid View
- [x] Phase 8 — Frontend
- [x] Phase 9 — Demo, Docs, Diagrams

## Key Decisions & Environment Notes
- **Python**: 3.15.2 detected on host; virtual environment at `.venv/`.
- **Docker**: Not installed/available in current host PATH; `docker-compose.yml` and `backend/Dockerfile` are provided for containerized PostgreSQL + FastAPI deployment, while local verification uses SQLite (`cloudsentry_local.db`) with SQLAlchemy 2.x portable types (`Uuid`, `JSON`) so both PostgreSQL and SQLite work identically.
- **Database Models (10)**: `User`, `Node`, `Metric`, `AnomalyEvent`, `Incident`, `IncidentTimeline`, `RecoveryAction`, `AuditLog`, `OptimizationRecommendation`, `FailureInjection`.
- **Auth & RBAC**: JWT access + refresh tokens, Argon2/bcrypt password hashing, roles `admin`, `operator`, `viewer`.

## How to Run (Phase 1)
```powershell
# Activate venv
.\.venv\Scripts\Activate.ps1

# Run migrations (from backend/)
cd backend
alembic upgrade head

# Start API
uvicorn app.main:app --reload --port 8000

# Run tests
pytest
```

## Known Issues
- Docker is not installed on the current Windows host, so `docker compose up` cannot be executed locally in this session.

# CloudSentry AI — All-Render Verification & Security Checklist

## 1. "Must Prove" Evidence Table

| # | Requirement | Command / Source | Observed Evidence |
|---|---|---|---|
| 1 | Auth, RBAC, 12-table PostgreSQL/SQLite schema, Alembic | `cd backend; ..\.venv\Scripts\python.exe -m pytest tests/test_phase1.py -v` | `5 passed`; 3 Alembic migrations applied (`bc39c04cb160 -> f615aa4bbb8b -> 1817aff43041 -> c30368ac118e`). |
| 2 | Embedded telemetry (`POST /nodes/{id}/metrics`), `DATABASE_URL` normalization, cold-start-aware prober | `cd backend; ..\.venv\Scripts\python.exe -m pytest tests/test_render_step2.py -v` | `3 passed`; `postgres://` normalized to `postgresql+psycopg2://`, `SLEEPING/COLD_START -> HEALTHY` raises 0 incidents. |
| 3 | 3 dependent sample services with token-protected, capped, auto-expiring `/chaos/*` & DB ground truth | `cd backend; ..\.venv\Scripts\python.exe -m pytest tests/test_render_step3.py -v` | `3 passed`; `503` without token, `401` wrong token, `422` over cap, 100% error rate auto-expires, `FailureInjection` written to DB. |
| 4 | PostgreSQL-persisted `IsolationForest` + Z-score (zero local disk) + 4-rule RCA | `.\.venv\Scripts\python.exe ml/train.py` & `pytest tests/test_phase4.py tests/test_render_step4.py -v` | `8 passed`; `MLModelArtifact` saved/reloaded from DB bytes; `IsolationForest F1=0.8597` vs `Z-Score F1=0.7787`. |
| 5 | Render-native self-healing (`RenderApiProvider`, DB allowlist, RBAC, cooldown, audit) | `cd backend; ..\.venv\Scripts\python.exe -m pytest tests/test_phase5.py -v` | `3 passed`; non-allowlisted `403`, viewer `403`, `POST /v1/services/{id}/restart` + `/health` verified, `RENDER_API_KEY` never leaked. *(Live Render service restart pending Blueprint deploy.)* |
| 6 | Frontend (`VITE_API_URL`, `wss://`, no `localhost` in prod, CSV/PDF export) | `cd frontend; $env:VITE_API_URL="https://cloudsentry-api.onrender.com"; npm run build` | `tsc -b && vite build` exited `0`; `LOCALHOST_MATCHES=0` in `dist/assets/*.js`. |
| 7 | `render.yaml` Blueprint + Smoke test | `.\.venv\Scripts\python.exe scripts/render_smoke_test.py` | `SMOKE_RC: 0`, `[1/6]`–`[6/6]` passed, `RENDER_SMOKE_TEST_PASSED`. |
| 8 | External >=10 chaos injections evaluation | `.\.venv\Scripts\python.exe scripts/evaluate_render_chaos.py --injections 12` | `12` chaos + `12` normal (`48` samples): `IsolationForest Precision=1.0, Recall=0.7083, F1=0.8293, FPR=0.0` vs `Z-Score F1=0.9231, FPR=0.1667`, `MTTD=0.3695s`, `MTTR=0.3162s`, `Latency=30.6ms mean`. |
| 9 | AWS EC2 status | [docs/AWS_DEPLOYMENT_GUIDE.md](AWS_DEPLOYMENT_GUIDE.md) | Explicitly labelled **`NOT VERIFIED`** (no AWS credentials available). |

## 2. Security Checklist
- **No secrets in repo/frontend**: `.env` gitignored; only `.env.example` committed; `RENDER_API_KEY` and `JWT_SECRET_KEY` server-side only.
- **No Docker daemon exposure**: `docker_proxy.py` removed; `RenderApiProvider` uses Render REST API with DB service-ID allowlist.
- **Input validation**: Pydantic v2 schemas on all backend & `/chaos/*` endpoints.
- **Login rate limiting**: `LOGIN_RATE_LIMIT=10/minute` verified (`429`).
- **CORS restricted**: Configured via `CORS_ORIGINS` env var.
- **Node keys hashed at rest**: SHA-256 (`hash_node_api_key`).
- **Audit trail**: `AuditLogMiddleware` + `recovery_service.py` log every privileged action and state transition.

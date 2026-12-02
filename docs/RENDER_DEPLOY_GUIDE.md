# CloudSentry AI — Render Deployment Guide

## 1. Prerequisites
- A Render account (`https://dashboard.render.com`) connected to your GitHub repository (`THARUN-RK/CLOUDSENTRY-AI`).
- A Render API Key (Account Settings → API Keys) for `RenderApiProvider` self-healing restarts.

## 2. Deploy via `render.yaml` Blueprint
1. In Render Dashboard, click **New + → Blueprint** and select `THARUN-RK/CLOUDSENTRY-AI`.
2. Render provisions:
   - `cloudsentry-db` (PostgreSQL Free tier — note: expires after 30 days on Free tier)
   - `cloudsentry-backend` (FastAPI Web Service; `startCommand` runs `alembic upgrade head` automatically)
   - `cloudsentry-frontend` (Static Site with `/* -> /index.html` SPA rewrite)
   - `cloudsentry-inventory`, `cloudsentry-orders`, `cloudsentry-billing` (3 sample Python Web Services)

## 3. Set `sync: false` Environment Variables
- **`cloudsentry-backend`**:
  - `CORS_ORIGINS`: `https://<your-frontend>.onrender.com`
  - `RENDER_API_KEY`: `<your-render-api-key>`
- **`cloudsentry-frontend`**:
  - `VITE_API_URL`: `https://<your-backend>.onrender.com` (trigger a manual deploy after setting so Vite bakes it into `dist/`)
- **Sample Services (`inventory`, `orders`, `billing`)**:
  - `CHAOS_TOKEN`: `<strong-random-token>`
  - `BACKEND_URL`: `https://<your-backend>.onrender.com`
  - `INVENTORY_URL` (on `orders`): `https://<your-inventory>.onrender.com`
  - `ORDERS_URL` (on `billing`): `https://<your-orders>.onrender.com`

## 4. Create Initial Admin User
Open the **cloudsentry-backend Shell** in Render Dashboard and run:
```bash
python -c "
from app.db.session import SessionLocal
from app.models.user import User
from app.core.security import hash_password
db = SessionLocal()
db.add(User(username='admin', email='admin@cloudsentry.ai', hashed_password=hash_password('ChangeMe123!'), role='admin', is_active=True))
db.commit()
print('Admin created')
"
```

## 5. Register Nodes & Configure Sample Service Keys
1. Log in to the frontend (`https://<your-frontend>.onrender.com`) as `admin`.
2. Go to **Infrastructure → Register New Node** for each sample service (`node_type=RENDER_SERVICE`, `health_url=https://<service>.onrender.com/health`, `render_service_id=srv-...`).
3. Copy the returned `node.id` (`NODE_ID`) and one-time `api_key` (`NODE_API_KEY`) into each sample service's Render Environment Variables and redeploy.
4. Go to **Self-Healing → DB Allowlist** and add each sample service's `srv-...` ID so operator-approved restarts are permitted.

## 6. Run Smoke Test
```bash
python scripts/render_smoke_test.py \
  --backend-url https://<your-backend>.onrender.com \
  --username admin \
  --password ChangeMe123!
```

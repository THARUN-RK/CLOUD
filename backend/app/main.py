"""CloudSentry AI FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import anomaly, audit, auth, failures, incidents, metrics, nodes, optimization, recovery, ws
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.middleware.audit import AuditLogMiddleware

settings = get_settings()
setup_logging(settings.LOG_LEVEL)

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Hybrid Cloud Monitoring, AI Anomaly Detection & Self-Healing Platform",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(AuditLogMiddleware)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")
app.include_router(nodes.router, prefix="/api/v1")
app.include_router(metrics.router, prefix="/api/v1")
app.include_router(ws.router, prefix="/api/v1")
app.include_router(anomaly.router, prefix="/api/v1")
app.include_router(incidents.router, prefix="/api/v1")
app.include_router(recovery.router, prefix="/api/v1")
app.include_router(failures.router, prefix="/api/v1")
app.include_router(optimization.router, prefix="/api/v1")


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Liveness health check."""
    return {"status": "ok", "app": settings.APP_NAME}

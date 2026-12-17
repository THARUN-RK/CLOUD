"""CloudSentry AI FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import anomaly, audit, auth, failures, incidents, integrations, metrics, nodes, optimization, recovery, ws
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.middleware.audit import AuditLogMiddleware
from app.services.prober import probe_all_render_services

settings = get_settings()
setup_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler: AsyncIOScheduler | None = None
    if settings.ENABLE_SCHEDULER:
        scheduler = AsyncIOScheduler()
        scheduler.add_job(
            probe_all_render_services,
            "interval",
            seconds=min(10, settings.PROBE_INTERVAL_SECONDS),
            id="render_service_prober",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.APP_NAME,
    version="0.2.0",
    description="All-Render Hybrid Cloud Monitoring, AI Anomaly Detection & Self-Healing Platform",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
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
app.include_router(integrations.router, prefix="/api/v1")


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    """Root API status and links."""
    return {
        "app": settings.APP_NAME,
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
        "dashboard": "https://tharun-rk.github.io/CLOUD/",
    }


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Liveness health check."""
    return {"status": "ok", "app": settings.APP_NAME}

"""Safe, capped, auto-expiring chaos endpoints for Render demo sample services."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hmac
import logging
import os
import random
import time
from typing import Callable

from fastapi import APIRouter, Depends, Header, HTTPException, status
import httpx
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = logging.getLogger("cloudsentry.chaos")

MAX_CPU_BURN_SECONDS = 15
MAX_MEMORY_MB = 128
MAX_LATENCY_MS = 2000
MAX_DURATION_SECONDS = 30


class ChaosState:
    def __init__(self, service_name: str, exit_fn: Callable[[int], None] | None = None) -> None:
        self.service_name = service_name
        self.exit_fn = exit_fn or os._exit
        self.latency_ms: int = 0
        self.latency_expires_at: datetime | None = None
        self.error_rate_percent: float = 0.0
        self.error_expires_at: datetime | None = None
        self.cpu_burn_active: bool = False
        self.memory_buffer: list[bytearray] = []
        self.memory_expires_at: datetime | None = None

    def clear_expired(self) -> None:
        now = datetime.now(timezone.utc)
        if self.latency_expires_at and now >= self.latency_expires_at:
            self.latency_ms = 0
            self.latency_expires_at = None
        if self.error_expires_at and now >= self.error_expires_at:
            self.error_rate_percent = 0.0
            self.error_expires_at = None
        if self.memory_expires_at and now >= self.memory_expires_at:
            self.memory_buffer.clear()
            self.memory_expires_at = None

    def status_dict(self) -> dict:
        self.clear_expired()
        return {
            "service": self.service_name,
            "demo_only": True,
            "is_simulated": True,
            "latency_ms": self.latency_ms,
            "latency_expires_at": self.latency_expires_at.isoformat() if self.latency_expires_at else None,
            "error_rate_percent": self.error_rate_percent,
            "error_expires_at": self.error_expires_at.isoformat() if self.error_expires_at else None,
            "cpu_burn_active": self.cpu_burn_active,
            "memory_pressure_mb": len(self.memory_buffer),
            "memory_expires_at": self.memory_expires_at.isoformat() if self.memory_expires_at else None,
        }


class ChaosMiddleware(BaseHTTPMiddleware):
    """Applies active latency and error-rate chaos to non-/chaos endpoints."""

    def __init__(self, app, state: ChaosState) -> None:
        super().__init__(app)
        self.state = state

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path.startswith("/chaos"):
            return await call_next(request)

        self.state.clear_expired()
        if self.state.latency_ms > 0:
            await asyncio.sleep(self.state.latency_ms / 1000.0)

        if self.state.error_rate_percent > 0 and random.uniform(0, 100) < self.state.error_rate_percent:
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "Injected chaos 500 error (DEMO_ONLY / SIMULATED)",
                    "service": self.state.service_name,
                },
            )

        return await call_next(request)


async def _log_ground_truth(injection_type: str, target: str, params: dict, duration_seconds: int) -> None:
    """Post chaos ground-truth start/end timestamps to backend DB if configured."""
    backend_url = os.getenv("BACKEND_URL", "").rstrip("/")
    node_id = os.getenv("NODE_ID", "").strip()
    node_key = os.getenv("NODE_API_KEY", "").strip()
    if not (backend_url and node_id and node_key):
        return

    now = datetime.now(timezone.utc)
    ended = now + timedelta(seconds=duration_seconds)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(
                f"{backend_url}/api/v1/nodes/{node_id}/chaos-log",
                json={
                    "injection_type": injection_type,
                    "target_container": target,
                    "parameters": params,
                    "started_at": now.isoformat(),
                    "ended_at": ended.isoformat(),
                },
                headers={"X-Node-Key": node_key},
            )
    except Exception as exc:
        logger.warning("Failed to record chaos ground truth: %s", exc)


def verify_chaos_token(x_chaos_token: str | None = Header(default=None, alias="X-Chaos-Token")) -> None:
    expected = os.getenv("CHAOS_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CHAOS_TOKEN is not configured on this service",
        )
    if not x_chaos_token or not hmac.compare_digest(x_chaos_token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid X-Chaos-Token")


class CpuBurnRequest(BaseModel):
    seconds: int = Field(default=5, ge=1, le=MAX_CPU_BURN_SECONDS)


class MemoryPressureRequest(BaseModel):
    mb: int = Field(default=32, ge=1, le=MAX_MEMORY_MB)
    duration_seconds: int = Field(default=10, ge=1, le=MAX_DURATION_SECONDS)


class LatencyRequest(BaseModel):
    ms: int = Field(default=500, ge=10, le=MAX_LATENCY_MS)
    duration_seconds: int = Field(default=15, ge=1, le=MAX_DURATION_SECONDS)


class ErrorRateRequest(BaseModel):
    percent: float = Field(default=50.0, ge=0.0, le=100.0)
    duration_seconds: int = Field(default=15, ge=1, le=MAX_DURATION_SECONDS)


class CrashRequest(BaseModel):
    confirm: bool = False


def create_chaos_router(state: ChaosState) -> APIRouter:
    router = APIRouter(prefix="/chaos", tags=["chaos"])

    @router.get("/status")
    def chaos_status(_: None = Depends(verify_chaos_token)) -> dict:
        return state.status_dict()

    @router.post("/cpu-burn")
    async def cpu_burn(payload: CpuBurnRequest, _: None = Depends(verify_chaos_token)) -> dict:
        async def _burn() -> None:
            state.cpu_burn_active = True
            end_t = time.monotonic() + payload.seconds
            try:
                while time.monotonic() < end_t:
                    _ = sum(i * i for i in range(5000))
                    await asyncio.sleep(0.01)
            finally:
                state.cpu_burn_active = False

        asyncio.create_task(_burn())
        await _log_ground_truth("cpu_stress", state.service_name, payload.model_dump(), payload.seconds)
        return {"status": "started", "demo_only": True, "type": "cpu_burn", "seconds": payload.seconds}

    @router.post("/memory-pressure")
    async def memory_pressure(payload: MemoryPressureRequest, _: None = Depends(verify_chaos_token)) -> dict:
        state.memory_buffer.clear()
        for _ in range(payload.mb):
            state.memory_buffer.append(bytearray(1024 * 1024))
        state.memory_expires_at = datetime.now(timezone.utc) + timedelta(seconds=payload.duration_seconds)

        async def _expire() -> None:
            await asyncio.sleep(payload.duration_seconds)
            state.clear_expired()

        asyncio.create_task(_expire())
        await _log_ground_truth("memory_pressure", state.service_name, payload.model_dump(), payload.duration_seconds)
        return {"status": "started", "demo_only": True, "type": "memory_pressure", **payload.model_dump()}

    @router.post("/latency")
    async def inject_latency(payload: LatencyRequest, _: None = Depends(verify_chaos_token)) -> dict:
        state.latency_ms = payload.ms
        state.latency_expires_at = datetime.now(timezone.utc) + timedelta(seconds=payload.duration_seconds)
        await _log_ground_truth("latency_injection", state.service_name, payload.model_dump(), payload.duration_seconds)
        return {"status": "started", "demo_only": True, "type": "latency", **payload.model_dump()}

    @router.post("/error-rate")
    async def inject_error_rate(payload: ErrorRateRequest, _: None = Depends(verify_chaos_token)) -> dict:
        state.error_rate_percent = payload.percent
        state.error_expires_at = datetime.now(timezone.utc) + timedelta(seconds=payload.duration_seconds)
        await _log_ground_truth("error_rate_injection", state.service_name, payload.model_dump(), payload.duration_seconds)
        return {"status": "started", "demo_only": True, "type": "error_rate", **payload.model_dump()}

    @router.post("/crash", status_code=status.HTTP_202_ACCEPTED)
    async def crash_service(payload: CrashRequest, _: None = Depends(verify_chaos_token)) -> dict:
        if not payload.confirm:
            raise HTTPException(status_code=400, detail="confirm=true required to crash service")
        await _log_ground_truth("container_kill", state.service_name, {"confirm": True}, 1)

        async def _exit_soon() -> None:
            await asyncio.sleep(0.2)
            state.exit_fn(1)

        asyncio.create_task(_exit_soon())
        return {"status": "crashing", "demo_only": True, "service": state.service_name}

    return router

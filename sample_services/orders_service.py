"""Sample Orders Microservice (Service B — depends on Inventory Service)."""

import asyncio
from contextlib import asynccontextmanager
import os
import time
import httpx
from fastapi import FastAPI, HTTPException

from chaos import ChaosMiddleware, ChaosState, create_chaos_router
from telemetry_reporter import ServiceMetricsTracker, TelemetryMiddleware, telemetry_loop

tracker = ServiceMetricsTracker()
chaos_state = ChaosState("orders-service")


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(telemetry_loop(tracker, "orders-service"))
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Orders Service", version="0.3.0", lifespan=lifespan)
app.add_middleware(TelemetryMiddleware, tracker=tracker)
app.add_middleware(ChaosMiddleware, state=chaos_state)
app.include_router(create_chaos_router(chaos_state))

INVENTORY_URL = os.getenv("INVENTORY_URL", "http://127.0.0.1:8101")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "orders-service"}


@app.get("/health/deep")
async def deep_health() -> dict[str, object]:
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{INVENTORY_URL}/health")
            resp.raise_for_status()
            upstream = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Inventory dependency unhealthy: {exc}")
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    return {
        "status": "healthy",
        "service": "orders-service",
        "upstream": upstream,
        "upstream_latency_ms": latency_ms,
    }


@app.get("/orders")
async def list_orders() -> dict[str, object]:
    async with httpx.AsyncClient(timeout=3.0) as client:
        resp = await client.get(f"{INVENTORY_URL}/items")
        resp.raise_for_status()
        inventory = resp.json()
    return {
        "service": "orders-service",
        "orders": [{"order_id": "ORD-1001", "sku": "CLD-001", "qty": 1}],
        "inventory_snapshot": inventory,
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8102"))
    uvicorn.run(app, host="0.0.0.0", port=port)

"""Sample Billing Microservice (Service C — depends on Orders Service)."""

import asyncio
from contextlib import asynccontextmanager
import os
import time
import httpx
from fastapi import FastAPI, HTTPException

from chaos import ChaosMiddleware, ChaosState, create_chaos_router
from telemetry_reporter import ServiceMetricsTracker, TelemetryMiddleware, telemetry_loop

tracker = ServiceMetricsTracker()
chaos_state = ChaosState("billing-service")


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(telemetry_loop(tracker, "billing-service"))
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Billing Service", version="0.3.0", lifespan=lifespan)
app.add_middleware(TelemetryMiddleware, tracker=tracker)
app.add_middleware(ChaosMiddleware, state=chaos_state)
app.include_router(create_chaos_router(chaos_state))

ORDERS_URL = os.getenv("ORDERS_URL", "http://127.0.0.1:8102")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "billing-service"}


@app.get("/invoices")
async def list_invoices() -> dict[str, object]:
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{ORDERS_URL}/orders")
            resp.raise_for_status()
            orders = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Orders dependency unhealthy: {exc}")
    return {
        "service": "billing-service",
        "invoices": [{"invoice_id": "INV-2001", "amount_usd": 30.37}],
        "orders_snapshot": orders,
        "upstream_latency_ms": round((time.perf_counter() - start) * 1000, 2),
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8103"))
    uvicorn.run(app, host="0.0.0.0", port=port)

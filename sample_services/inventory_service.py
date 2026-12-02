"""Sample Inventory Microservice (Service A — upstream dependency)."""

import asyncio
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI

from chaos import ChaosMiddleware, ChaosState, create_chaos_router
from telemetry_reporter import ServiceMetricsTracker, TelemetryMiddleware, telemetry_loop

tracker = ServiceMetricsTracker()
chaos_state = ChaosState("inventory-service")


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(telemetry_loop(tracker, "inventory-service"))
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Inventory Service", version="0.3.0", lifespan=lifespan)
app.add_middleware(TelemetryMiddleware, tracker=tracker)
app.add_middleware(ChaosMiddleware, state=chaos_state)
app.include_router(create_chaos_router(chaos_state))

INVENTORY = [
    {"sku": "CLD-001", "name": "Compute Node Small", "stock": 42},
    {"sku": "CLD-002", "name": "Managed Postgres", "stock": 15},
]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "inventory-service"}


@app.get("/items")
def list_items() -> dict[str, object]:
    return {"service": "inventory-service", "items": INVENTORY}


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8101"))
    uvicorn.run(app, host="0.0.0.0", port=port)

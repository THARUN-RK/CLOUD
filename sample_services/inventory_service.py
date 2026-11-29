"""Sample Inventory Microservice (upstream dependency for Orders Service)."""

import os
from fastapi import FastAPI

app = FastAPI(title="Inventory Service", version="0.1.0")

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

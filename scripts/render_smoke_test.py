"""Smoke test script against live CloudSentry AI URLs (Render or local stack).

Verifies:
  1. GET /health
  2. POST /api/v1/auth/login
  3. POST /api/v1/nodes/register + POST /api/v1/nodes/{id}/metrics
  4. WS /api/v1/ws/metrics live broadcast
  5. POST /api/v1/anomaly/analyze
  6. POST /api/v1/recovery/allowlist + propose -> submit -> approve (and optional execute)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid

import requests
import websockets


def run_smoke_test(
    backend_url: str,
    username: str,
    password: str,
    service_id: str,
    health_url: str | None,
    execute_restart: bool,
) -> None:
    base = backend_url.rstrip("/")

    # 1. Health
    h = requests.get(f"{base}/health", timeout=60.0)
    h.raise_for_status()
    print(f"[1/6] GET /health -> {h.status_code} {h.json()}")

    # 2. Login
    login = requests.post(
        f"{base}/api/v1/auth/login",
        json={"username_or_email": username, "password": password},
        timeout=30.0,
    )
    login.raise_for_status()
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[2/6] POST /api/v1/auth/login -> 200 OK")

    # 3. Register node & ingest container-level metric
    node_name = f"smoke-node-{uuid.uuid4().hex[:6]}"
    reg = requests.post(
        f"{base}/api/v1/nodes/register",
        json={
            "name": node_name,
            "hostname": base.replace("https://", "").replace("http://", ""),
            "environment": "render",
            "node_type": "RENDER_SERVICE",
            "health_url": health_url,
            "render_service_id": service_id,
            "is_simulated": True,
        },
        headers=headers,
        timeout=30.0,
    )
    reg.raise_for_status()
    node_id = reg.json()["node"]["id"]
    node_key = reg.json()["api_key"]
    print(f"[3/6] POST /api/v1/nodes/register -> {node_id}")

    # 4. WebSocket live broadcast on /nodes/{id}/metrics ingest
    async def ws_check() -> None:
        ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
        async with websockets.connect(f"{ws_base}/api/v1/ws/metrics?token={token}") as ws:
            hello = json.loads(await ws.recv())
            assert hello["event"] == "connected"
            m = requests.post(
                f"{base}/api/v1/nodes/{node_id}/metrics",
                json={
                    "cpu_percent": 94.0,
                    "memory_percent": 89.0,
                    "app_latency_ms": 310.0,
                    "error_rate": 25.0,
                    "source": "container_agent",
                    "is_simulated": True,
                },
                headers={"X-Node-Key": node_key},
                timeout=30.0,
            )
            m.raise_for_status()
            frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=10.0))
            assert frame["event"] == "metric_ingested"
            print(f"[4/6] WS /api/v1/ws/metrics received live metric cpu={frame['data']['cpu_percent']}% error_rate={frame['data']['error_rate']}%")

    asyncio.run(ws_check())

    # 5. Anomaly analyze
    anom = requests.post(
        f"{base}/api/v1/anomaly/analyze",
        json={"node_id": node_id, "window_size": 5},
        headers=headers,
        timeout=30.0,
    )
    anom.raise_for_status()
    anom_data = anom.json()
    print(f"[5/6] POST /api/v1/anomaly/analyze -> is_anomaly={anom_data['anomaly']['is_anomaly']} score={anom_data['anomaly']['anomaly_score']}")

    # 6. Allowlist + Recovery propose -> submit -> approve (-> optional execute)
    requests.post(
        f"{base}/api/v1/recovery/allowlist",
        json={"service_id": service_id, "service_name": node_name, "health_url": health_url},
        headers=headers,
        timeout=30.0,
    ).raise_for_status()

    prop = requests.post(
        f"{base}/api/v1/recovery/propose",
        json={"node_id": node_id, "incident_id": anom_data.get("incident_id"), "target_container": service_id, "is_simulated": True},
        headers=headers,
        timeout=30.0,
    )
    prop.raise_for_status()
    act_id = prop.json()["id"]
    requests.post(f"{base}/api/v1/recovery/{act_id}/submit", headers=headers, timeout=30.0).raise_for_status()
    app_r = requests.post(f"{base}/api/v1/recovery/{act_id}/approve", headers=headers, timeout=30.0)
    app_r.raise_for_status()
    final_status = app_r.json()["status"]

    if execute_restart:
        exe = requests.post(f"{base}/api/v1/recovery/{act_id}/execute", headers=headers, timeout=60.0)
        exe.raise_for_status()
        final_status = exe.json()["status"]

    print(f"[6/6] Recovery {act_id} -> status={final_status}")
    print("RENDER_SMOKE_TEST_PASSED")


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudSentry AI Live Smoke Test")
    parser.add_argument("--backend-url", default="http://127.0.0.1:8002")
    parser.add_argument("--username", default="eval_op")
    parser.add_argument("--password", default="Password123!")
    parser.add_argument("--service-id", default="srv-smoke-sample-1")
    parser.add_argument("--health-url", default=None)
    parser.add_argument("--execute-restart", action="store_true")
    args = parser.parse_args()

    run_smoke_test(
        backend_url=args.backend_url,
        username=args.username,
        password=args.password,
        service_id=args.service_id,
        health_url=args.health_url,
        execute_restart=args.execute_restart,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

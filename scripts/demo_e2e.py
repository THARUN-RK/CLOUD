"""CloudSentry AI — 11-Step End-to-End Demo Script."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
import uuid

import requests
import websockets


def run_demo(backend_url: str = "http://127.0.0.1:8002", probe_url: str = "http://127.0.0.1:8102/health/deep") -> None:
    py = sys.executable

    # Step 1: Health check
    h = requests.get(f"{backend_url}/health", timeout=5.0)
    h.raise_for_status()
    print(f"[1/11] Health check OK: {h.json()}")

    # Step 2: Login as operator
    login = requests.post(
        f"{backend_url}/api/v1/auth/login",
        json={"username_or_email": "eval_op", "password": "Password123!"},
        timeout=5.0,
    )
    login.raise_for_status()
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[2/11] Authenticated operator JWT obtained")

    # Step 3: Register a local node
    node_name = f"demo-node-{uuid.uuid4().hex[:6]}"
    reg = requests.post(
        f"{backend_url}/api/v1/nodes/register",
        json={"name": node_name, "hostname": "localhost", "environment": "local", "is_simulated": False},
        headers=headers,
        timeout=5.0,
    )
    reg.raise_for_status()
    node_id = reg.json()["node"]["id"]
    node_key = reg.json()["api_key"]
    print(f"[3/11] Registered node '{node_name}' (id={node_id}, key hashed at rest)")

    # Step 4-6: Connect WebSocket, run real agent against sample services, verify WS + DB latest
    async def ws_and_agent() -> None:
        ws_url = backend_url.replace("http://", "ws://") + f"/api/v1/ws/metrics?token={token}"
        async with websockets.connect(ws_url) as ws:
            hello = json.loads(await ws.recv())
            print(f"[4/11] WebSocket connected: {hello}")

            res = subprocess.run(
                [
                    py,
                    "agent/agent.py",
                    "--backend-url",
                    backend_url,
                    "--node-key",
                    node_key,
                    "--probe-url",
                    probe_url,
                    "--count",
                    "2",
                    "--interval",
                    "0.3",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            print(f"[5/11] Real agent ingested 2 samples (rc={res.returncode})")
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
            print(f"[6/11] WebSocket received live metric: cpu={msg['data']['cpu_percent']}% latency={msg['data']['app_latency_ms']}ms")

    asyncio.run(ws_and_agent())

    # Step 7: Ingest SIMULATED anomaly spike & run ML analysis
    for _ in range(3):
        requests.post(
            f"{backend_url}/api/v1/metrics/ingest",
            json={
                "cpu_percent": 96.5,
                "memory_percent": 92.0,
                "disk_percent": 44.0,
                "app_latency_ms": 480.0,
                "container_restarts": 2,
                "is_simulated": True,
            },
            headers={"X-Node-Key": node_key},
            timeout=5.0,
        ).raise_for_status()

    anom = requests.post(
        f"{backend_url}/api/v1/anomaly/analyze",
        json={"node_id": node_id, "window_size": 5},
        headers=headers,
        timeout=30.0,
    )
    anom.raise_for_status()
    anom_data = anom.json()
    incident_id = anom_data["incident_id"]
    print(f"[7/11] Anomaly analyzed: is_anomaly={anom_data['anomaly']['is_anomaly']} score={anom_data['anomaly']['anomaly_score']} incident_id={incident_id}")

    # Step 8: Run Rule-Based RCA on auto-created incident
    rca = requests.post(f"{backend_url}/api/v1/incidents/{incident_id}/analyze-rca", headers=headers, timeout=5.0)
    rca.raise_for_status()
    print(f"[8/11] RCA matched rule='{rca.json()['rule_id']}' ({rca.json()['score_type']}={rca.json()['rule_match_score']})")

    # Step 9: Propose -> Submit -> Approve self-healing recovery
    prop = requests.post(
        f"{backend_url}/api/v1/recovery/propose",
        json={"node_id": node_id, "incident_id": incident_id, "target_container": "cloudsentry-orders-service", "is_simulated": True},
        headers=headers,
        timeout=5.0,
    )
    prop.raise_for_status()
    rec_id = prop.json()["id"]
    requests.post(f"{backend_url}/api/v1/recovery/{rec_id}/submit", headers=headers, timeout=5.0).raise_for_status()
    app_r = requests.post(f"{backend_url}/api/v1/recovery/{rec_id}/approve", headers=headers, timeout=5.0)
    app_r.raise_for_status()
    print(f"[9/11] Recovery action {rec_id} state='{app_r.json()['status']}' (allowlisted & audited)")

    # Step 10: Acknowledge & Resolve incident
    requests.post(f"{backend_url}/api/v1/incidents/{incident_id}/acknowledge", json={"note": "Demo ack"}, headers=headers, timeout=5.0).raise_for_status()
    res_inc = requests.post(f"{backend_url}/api/v1/incidents/{incident_id}/resolve", json={"note": "Demo resolved"}, headers=headers, timeout=5.0)
    res_inc.raise_for_status()
    print(f"[10/11] Incident {incident_id} status='{res_inc.json()['status']}'")

    # Step 11: Optimization & Hybrid summary
    hyb = requests.get(f"{backend_url}/api/v1/optimization/hybrid-summary", headers=headers, timeout=5.0)
    hyb.raise_for_status()
    print(f"[11/11] Hybrid summary: local={hyb.json()['local_count']} aws={hyb.json()['aws_count']} ({hyb.json()['aws_verification_note']})")
    print("DEMO_E2E_SUCCESS")


if __name__ == "__main__":
    run_demo()

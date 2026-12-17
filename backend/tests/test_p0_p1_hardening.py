"""Tests for P0 security hardening and P1 multi-cloud recovery dispatch."""

from __future__ import annotations

from unittest.mock import patch
import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_credentials, encrypt_credentials, verify_node_api_key
from app.models.integration import CloudIntegration
from app.models.user import User
from app.providers.base import RestartResult
from app.providers.digitalocean_adapter import DigitalOceanAdapter


def _admin_headers(client: TestClient, db_session: Session, username: str = "admin_p0p1") -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": f"{username}@example.com", "username": username, "password": "Password123!"},
    )
    u = db_session.scalar(select(User).where(User.username == username))
    assert u is not None
    u.role = "admin"
    db_session.commit()
    login = client.post("/api/v1/auth/login", json={"username_or_email": username, "password": "Password123!"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_p0_dedicated_credentials_encryption_key_decoupled_from_jwt() -> None:
    """Rotating JWT_SECRET_KEY must not break credential decryption when CREDENTIALS_ENCRYPTION_KEY is set."""
    settings = get_settings()
    orig_enc = settings.CREDENTIALS_ENCRYPTION_KEY
    orig_jwt = settings.JWT_SECRET_KEY
    try:
        settings.CREDENTIALS_ENCRYPTION_KEY = "dedicated-encryption-secret-32bytes"
        settings.JWT_SECRET_KEY = "jwt-secret-v1"
        ciphertext = encrypt_credentials(json.dumps({"api_token": "secret-tok"}))

        # Rotate JWT secret
        settings.JWT_SECRET_KEY = "jwt-secret-v2"
        decrypted = json.loads(decrypt_credentials(ciphertext))
        assert decrypted["api_token"] == "secret-tok"
    finally:
        settings.CREDENTIALS_ENCRYPTION_KEY = orig_enc
        settings.JWT_SECRET_KEY = orig_jwt


def test_p0_constant_time_node_key_verification() -> None:
    from app.core.security import generate_node_api_key, hash_node_api_key

    raw = generate_node_api_key()
    hashed = hash_node_api_key(raw)
    assert verify_node_api_key(raw, hashed) is True
    assert verify_node_api_key("wrong_key", hashed) is False


def test_p1_multicloud_recovery_dispatch_to_adapter_and_missing_integration(
    client: TestClient, db_session: Session
) -> None:
    """execute_recovery() dispatches non-Render nodes to their CloudProviderAdapter using linked CloudIntegration."""
    headers = _admin_headers(client, db_session)

    # Create a DigitalOcean integration directly in DB
    integ = CloudIntegration(
        name="do-prod",
        provider="digitalocean",
        auth_method="api_token",
        encrypted_credentials=encrypt_credentials(json.dumps({"api_token": "do_tok_123"})),
        status="CONNECTED",
    )
    db_session.add(integ)
    db_session.commit()
    db_session.refresh(integ)

    # Register DO node linked to integ
    reg = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "do-web-01",
            "hostname": "do-web-01.example.com",
            "environment": "production",
            "cloud_provider": "digitalocean",
            "platform": "droplet_vm",
            "node_type": "VM",
            "integration_id": str(integ.id),
            "health_url": "https://do-web-01.example.com/health",
        },
    )
    assert reg.status_code == 201
    node_id = reg.json()["node"]["id"]

    # Allowlist droplet ID
    al = client.post(
        "/api/v1/recovery/allowlist",
        headers=headers,
        json={"service_id": "droplet-777", "service_name": "do-web-01"},
    )
    assert al.status_code == 201

    prop = client.post(
        "/api/v1/recovery/propose",
        headers=headers,
        json={"node_id": node_id, "target_container": "droplet-777", "action_type": "restart_droplet"},
    )
    assert prop.status_code == 201
    action_id = prop.json()["id"]
    assert client.post(f"/api/v1/recovery/{action_id}/submit", headers=headers).status_code == 200
    assert client.post(f"/api/v1/recovery/{action_id}/approve", headers=headers).status_code == 200

    with patch.object(
        DigitalOceanAdapter,
        "restart_resource",
        return_value=RestartResult(supported=True, success=True, message="DigitalOcean droplet reboot initiated"),
    ) as mock_restart:
        exe = client.post(f"/api/v1/recovery/{action_id}/execute", headers=headers)
        assert exe.status_code == 200
        assert exe.json()["status"] == "verified"
        assert "DigitalOcean droplet reboot initiated" in exe.json()["result_message"]
        mock_restart.assert_called_once()

    # Node without linked integration should fail cleanly with clear message
    reg_no_int = client.post(
        "/api/v1/nodes/register",
        headers=headers,
        json={
            "name": "do-unlinked",
            "hostname": "do-unlinked.example.com",
            "environment": "production",
            "cloud_provider": "digitalocean",
            "platform": "droplet_vm",
            "node_type": "VM",
        },
    )
    node2_id = reg_no_int.json()["node"]["id"]
    client.post(
        "/api/v1/recovery/allowlist",
        headers=headers,
        json={"service_id": "droplet-888", "service_name": "do-unlinked"},
    )
    p2 = client.post(
        "/api/v1/recovery/propose",
        headers=headers,
        json={"node_id": node2_id, "target_container": "droplet-888"},
    ).json()["id"]
    client.post(f"/api/v1/recovery/{p2}/submit", headers=headers)
    client.post(f"/api/v1/recovery/{p2}/approve", headers=headers)
    exe2 = client.post(f"/api/v1/recovery/{p2}/execute", headers=headers)
    assert exe2.status_code == 200
    assert exe2.json()["status"] == "failed"
    assert "No CloudIntegration linked" in exe2.json()["result_message"]

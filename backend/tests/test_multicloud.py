"""Multi-cloud architecture tests: 9 adapters, encrypted integrations, OTel ingest, and unsupported recovery."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, decrypt_credentials, hash_node_api_key, hash_password
from app.models.integration import CloudIntegration
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User
from app.providers.registry import ADAPTER_REGISTRY


def _seed_user(db: Session, username: str, role: str) -> User:
    u = User(
        username=username,
        email=f"{username}@example.com",
        hashed_password=hash_password("Password123!"),
        role=role,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_all_9_provider_adapters_registered_and_honest():
    expected = {"render", "aws", "gcp", "azure", "vercel", "netlify", "railway", "flyio", "digitalocean"}
    assert expected == set(ADAPTER_REGISTRY.keys())

    # Without credentials, every adapter reports NOT_CONNECTED (never fake CONNECTED)
    for slug, adapter in ADAPTER_REGISTRY.items():
        res = adapter.validate_credentials({})
        assert res.status == "NOT_CONNECTED", f"{slug} should be NOT_CONNECTED with empty creds"

    # Serverless adapters explicitly mark restart unsupported
    assert ADAPTER_REGISTRY["vercel"].capabilities.supports_restart is False
    assert ADAPTER_REGISTRY["netlify"].capabilities.supports_restart is False


def test_cloud_integration_encryption_rbac_and_disconnect(client, db_session: Session):
    viewer = _seed_user(db_session, "mc_viewer", "viewer")
    op = _seed_user(db_session, "mc_op", "operator")
    viewer_tok = create_access_token(str(viewer.id), viewer.role)
    op_tok = create_access_token(str(op.id), op.role)

    # Viewer can list supported providers, cannot create integration
    provs = client.get("/api/v1/integrations/providers", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert provs.status_code == 200
    assert len(provs.json()) == 9

    assert client.post(
        "/api/v1/integrations",
        json={"name": "v1", "provider": "vercel", "auth_method": "api_token", "credentials": {}},
        headers={"Authorization": f"Bearer {viewer_tok}"},
    ).status_code == 403

    # Operator creates integration with empty creds -> stored encrypted, status=NOT_CONNECTED, secret never returned
    created = client.post(
        "/api/v1/integrations",
        json={
            "name": "aws-demo-account",
            "provider": "aws",
            "auth_method": "iam_role",
            "credentials": {"role_arn": "arn:aws:iam::123456789012:role/CloudSentryReadOnly"},
        },
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["status"] in {"NOT_TESTED", "NOT_CONNECTED"}
    assert "encrypted_credentials" not in body
    assert "123456789012" not in str(body)

    db_row = db_session.scalar(select(CloudIntegration).where(CloudIntegration.name == "aws-demo-account"))
    assert db_row is not None
    assert "123456789012" not in db_row.encrypted_credentials
    assert "123456789012" in decrypt_credentials(db_row.encrypted_credentials)

    # Disconnect
    del_resp = client.delete(f"/api/v1/integrations/{db_row.id}", headers={"Authorization": f"Bearer {op_tok}"})
    assert del_resp.status_code == 204


def test_otel_ingest_and_unsupported_serverless_restart(client, db_session: Session):
    op = _seed_user(db_session, "mc_op2", "operator")
    op_tok = create_access_token(str(op.id), op.role)
    raw_key = "csn_otel_test_key"

    node = Node(
        name="vercel-web-app",
        hostname="my-app.vercel.app",
        environment="production",
        cloud_provider="vercel",
        platform="serverless",
        node_type="SERVERLESS",
        api_key_hash=hash_node_api_key(raw_key),
        status="online",
    )
    db_session.add(node)
    db_session.commit()
    db_session.refresh(node)

    # OpenTelemetry OTLP JSON ingest
    otel_payload = {
        "resourceMetrics": [
            {
                "scopeMetrics": [
                    {
                        "metrics": [
                            {"name": "http.server.duration", "gauge": {"dataPoints": [{"asDouble": 42.5}]}},
                            {"name": "http.server.error_rate", "gauge": {"dataPoints": [{"asDouble": 0.5}]}},
                        ]
                    }
                ]
            }
        ]
    }
    ing = client.post(
        f"/api/v1/nodes/{node.id}/otel",
        json=otel_payload,
        headers={"X-Node-Key": raw_key},
    )
    assert ing.status_code == 201
    m_body = ing.json()
    assert m_body["source"] == "opentelemetry"
    assert m_body["app_latency_ms"] == 42.5
    assert m_body["metric_availability"]["cpu"] is False
    assert m_body["metric_availability"]["latency"] is True

    # Serverless restart rejected clearly
    rec = client.post(
        "/api/v1/recovery/propose",
        json={"node_id": str(node.id), "target_container": "vercel-web-app"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert rec.status_code == 400
    assert "unsupported" in rec.json()["detail"].lower()

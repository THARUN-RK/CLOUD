"""Phase 7 tests: Idle-resource optimization, assumed pricing table, and hybrid Local vs AWS view."""

from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_node_api_key, hash_password
from app.models.metric import Metric
from app.models.node import Node
from app.models.user import User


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


def _seed_node(db: Session, name: str, env: str = "local", is_sim: bool = False) -> Node:
    n = Node(
        name=name,
        hostname="localhost" if env == "local" else "ec2-demo.internal",
        environment=env,
        is_simulated=is_sim,
        api_key_hash=hash_node_api_key(f"key-{name}"),
        status="online",
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def test_pricing_idle_detection_and_hybrid_view(client, db_session: Session):
    viewer = _seed_user(db_session, "p7_viewer", "viewer")
    op = _seed_user(db_session, "p7_op", "operator")
    local_node = _seed_node(db_session, "p7-local", env="local", is_sim=False)
    aws_node = _seed_node(db_session, "p7-aws", env="aws", is_sim=True)

    viewer_tok = create_access_token(str(viewer.id), viewer.role)
    op_tok = create_access_token(str(op.id), op.role)

    # Pricing table is labelled "assumed pricing"
    pricing = client.get("/api/v1/optimization/pricing", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert pricing.status_code == 200
    assert pricing.json()["pricing_label"] == "assumed pricing"

    # Seed idle metrics for local_node
    for _ in range(3):
        db_session.add(
            Metric(
                node_id=local_node.id,
                cpu_percent=5.2,
                memory_percent=22.0,
                disk_percent=18.0,
                is_simulated=False,
            )
        )
    db_session.commit()

    # Viewer cannot trigger analysis
    assert client.post(
        "/api/v1/optimization/analyze",
        json={"node_id": str(local_node.id)},
        headers={"Authorization": f"Bearer {viewer_tok}"},
    ).status_code == 403

    # Operator runs idle-resource analysis
    recs = client.post(
        "/api/v1/optimization/analyze",
        json={"node_id": str(local_node.id)},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert recs.status_code == 200
    items = recs.json()
    assert len(items) == 3
    assert all("assumed pricing" in r["assumed_pricing_note"] for r in items)

    # Dismiss one recommendation
    rec_id = items[0]["id"]
    upd = client.patch(
        f"/api/v1/optimization/recommendations/{rec_id}/status",
        json={"status": "dismissed"},
        headers={"Authorization": f"Bearer {op_tok}"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "dismissed"

    # Hybrid summary separates local vs aws and marks AWS NOT VERIFIED
    hybrid = client.get("/api/v1/optimization/hybrid-summary", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert hybrid.status_code == 200
    h = hybrid.json()
    assert h["local_count"] == 1
    assert h["aws_count"] == 1
    assert "NOT VERIFIED" in h["aws_verification_note"]
    assert h["aws_nodes"][0]["aws_verification_status"] == "NOT VERIFIED"
    assert h["local_nodes"][0]["is_idle"] is True

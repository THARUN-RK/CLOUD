"""Anomaly detection inference service and incident auto-creation."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
import uuid

import joblib
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.ml.features import build_feature_dataframe, classify_severity, zscore_detect
from app.models.anomaly import AnomalyEvent
from app.models.incident import Incident, IncidentTimeline
from app.models.metric import Metric
from app.models.node import Node
from app.services.rca_engine import evaluate_root_cause

DEFAULT_ARTIFACT_PATH = Path(__file__).resolve().parents[3] / "ml" / "artifacts" / "isolation_forest.joblib"


@lru_cache(maxsize=1)
def load_model_bundle(artifact_path: str = str(DEFAULT_ARTIFACT_PATH)) -> dict[str, Any]:
    path = Path(artifact_path)
    if not path.exists():
        raise FileNotFoundError(f"Trained anomaly model not found at {path}. Run ml/train.py first.")
    return joblib.load(path)


def analyze_node_metrics(
    db: Session,
    node: Node,
    window_size: int = 10,
    artifact_path: Path | None = None,
) -> tuple[AnomalyEvent, bool, float, uuid.UUID | None, bool]:
    """Run IsolationForest + Z-score on recent node metrics, persist AnomalyEvent, and auto-create Incident."""
    rows = list(
        db.scalars(
            select(Metric)
            .where(Metric.node_id == node.id)
            .order_by(desc(Metric.recorded_at))
            .limit(window_size)
        ).all()
    )
    if not rows:
        raise ValueError("No metrics available for this node to analyze")

    rows.reverse()  # chronological for rolling stats
    latest = rows[-1]

    feature_rows = [
        {
            "cpu_percent": m.cpu_percent,
            "memory_percent": m.memory_percent,
            "disk_percent": m.disk_percent,
            "net_rx_bytes": m.net_rx_bytes,
            "net_tx_bytes": m.net_tx_bytes,
            "app_latency_ms": m.app_latency_ms,
            "container_restarts": m.container_restarts,
        }
        for m in rows
    ]
    features_df = build_feature_dataframe(feature_rows)
    latest_features = features_df.iloc[[-1]].to_numpy()

    bundle = load_model_bundle(str(artifact_path or DEFAULT_ARTIFACT_PATH))
    pipeline = bundle["pipeline"]
    thresholds = bundle["thresholds"]

    score = round(float(pipeline.decision_function(latest_features)[0]), 6)
    is_anomaly, severity = classify_severity(score, thresholds)

    z_anom, z_max, z_features = zscore_detect(
        latest_features[0],
        bundle["baseline_mean"],
        bundle["baseline_std"],
        z_threshold=3.0,
    )

    event = AnomalyEvent(
        node_id=node.id,
        metric_id=latest.id,
        detector="isolation_forest",
        anomaly_score=score,
        severity=severity,
        is_anomaly=is_anomaly,
        details={
            "z_score_anomaly": z_anom,
            "z_score_max": z_max,
            "z_score_triggered_features": z_features,
            "thresholds": thresholds,
            "latest_snapshot": feature_rows[-1],
        },
        is_simulated=latest.is_simulated or node.is_simulated,
        detected_at=datetime.now(timezone.utc),
    )
    db.add(event)

    incident_created = False
    incident_id: uuid.UUID | None = None
    if is_anomaly:
        existing_open = db.scalar(
            select(Incident).where(
                Incident.node_id == node.id,
                Incident.status == "open",
            )
        )
        if existing_open is None:
            rca_snapshot = dict(feature_rows[-1])
            rca_snapshot["container_health"] = latest.container_health
            rca = evaluate_root_cause(rca_snapshot)
            incident = Incident(
                node_id=node.id,
                title=f"Anomaly detected on {node.name} ({severity})",
                description=f"IsolationForest score={score} (severity={severity}), z_max={z_max}",
                status="open",
                severity=severity,
                root_cause_rule=rca.rule_id,
                root_cause_confidence=rca.rule_match_score,
                root_cause_evidence={
                    "rule_name": rca.rule_name,
                    "score_type": rca.score_type,
                    "triggered_metrics": rca.evidence,
                    "recommended_action": rca.recommended_action,
                },
            )
            db.add(incident)
            db.flush()
            timeline = IncidentTimeline(
                incident_id=incident.id,
                event_type="created",
                message=f"Auto-created from anomaly score={score} (severity={severity}); RCA={rca.rule_id}",
                metadata_json={"anomaly_score": score, "z_score_max": z_max, "rule_id": rca.rule_id},
            )
            db.add(timeline)
            incident_created = True
            incident_id = incident.id
        else:
            incident_id = existing_open.id

    db.commit()
    db.refresh(event)
    return event, z_anom, z_max, incident_id, incident_created

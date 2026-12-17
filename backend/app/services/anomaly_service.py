"""Anomaly detection inference service with PostgreSQL-persisted model (no local disk reliance)."""

from __future__ import annotations

from datetime import datetime, timezone
import io
from typing import Any
import uuid

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.ml.features import FEATURE_COLUMNS, build_feature_dataframe, classify_severity, zscore_detect
from app.models.anomaly import AnomalyEvent
from app.models.incident import Incident, IncidentTimeline
from app.models.metric import Metric
from app.models.ml_model import MLModelArtifact
from app.models.node import Node
from app.services.rca_engine import evaluate_root_cause

MODEL_NAME = "isolation_forest"
_IN_MEMORY_CACHE: dict[str, Any] = {}


def _train_baseline_bundle_in_memory(n_samples: int = 700, seed: int = 42) -> dict[str, Any]:
    """Train a clean SIMULATED baseline IsolationForest + Z-score bundle when DB has no model yet."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_samples, dtype=float)
    df = pd.DataFrame(
        {
            "cpu_percent": np.clip(25.0 + 8.0 * np.sin(2 * np.pi * t / 180.0) + rng.normal(0, 2.5, n_samples), 0.0, 100.0),
            "memory_percent": np.clip(52.0 + 4.0 * np.sin(2 * np.pi * t / 300.0) + rng.normal(0, 1.5, n_samples), 0.0, 100.0),
            "disk_percent": np.clip(42.0 + 0.005 * t + rng.normal(0, 0.3, n_samples), 0.0, 100.0),
            "net_rx_bytes": np.clip(15000.0 + 2500.0 * np.sin(2 * np.pi * t / 120.0) + rng.normal(0, 800.0, n_samples), 0.0, None),
            "net_tx_bytes": np.clip(12000.0 + 2000.0 * np.cos(2 * np.pi * t / 120.0) + rng.normal(0, 600.0, n_samples), 0.0, None),
            "app_latency_ms": np.clip(22.0 + 3.0 * np.sin(2 * np.pi * t / 90.0) + rng.normal(0, 2.0, n_samples), 1.0, None),
            "error_rate": np.clip(rng.normal(0.2, 0.2, n_samples), 0.0, 2.0),
            "probe_failures": np.zeros(n_samples, dtype=float),
            "container_restarts": np.zeros(n_samples, dtype=float),
        }
    )
    X_train = build_feature_dataframe(df).to_numpy()
    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("model", IsolationForest(n_estimators=150, contamination=0.02, random_state=42)),
        ]
    )
    pipeline.fit(X_train)

    train_scores = pipeline.decision_function(X_train)
    p2 = float(np.percentile(train_scores, 2.0))
    p05 = float(np.percentile(train_scores, 0.5))
    thresholds = {
        "anomaly_cutoff": 0.0,
        "medium_cutoff": round(min(-0.03, p2), 4),
        "high_cutoff": round(min(-0.08, p05), 4),
        "critical_cutoff": round(min(-0.14, p05 - 0.06), 4),
    }
    return {
        "pipeline": pipeline,
        "feature_columns": FEATURE_COLUMNS,
        "baseline_mean": np.mean(X_train, axis=0),
        "baseline_std": np.std(X_train, axis=0),
        "thresholds": thresholds,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "data_source": "SIMULATED_STARTUP_BASELINE",
    }


def save_model_bundle_to_db(db: Session, bundle: dict[str, Any], model_name: str = MODEL_NAME) -> None:
    """Serialize and upsert a trained model bundle into PostgreSQL/DB."""
    buf = io.BytesIO()
    joblib.dump(bundle, buf)
    raw_bytes = buf.getvalue()

    existing = db.scalar(select(MLModelArtifact).where(MLModelArtifact.model_name == model_name))
    meta = {
        "feature_columns": bundle.get("feature_columns", FEATURE_COLUMNS),
        "thresholds": bundle.get("thresholds"),
        "data_source": bundle.get("data_source", "UNKNOWN"),
        "trained_at": bundle.get("trained_at"),
    }
    if existing is None:
        db.add(MLModelArtifact(model_name=model_name, artifact_bytes=raw_bytes, metadata_json=meta))
    else:
        existing.artifact_bytes = raw_bytes
        existing.metadata_json = meta
        existing.trained_at = datetime.now(timezone.utc)
    db.commit()
    _IN_MEMORY_CACHE[model_name] = bundle


def load_model_bundle_from_db(db: Session, model_name: str = MODEL_NAME) -> dict[str, Any]:
    """Load model bundle from DB (or train & persist on first run; never relies on local disk)."""
    if model_name in _IN_MEMORY_CACHE:
        return _IN_MEMORY_CACHE[model_name]

    row = db.scalar(select(MLModelArtifact).where(MLModelArtifact.model_name == model_name))
    if row is not None:
        bundle = joblib.load(io.BytesIO(row.artifact_bytes))
        _IN_MEMORY_CACHE[model_name] = bundle
        return bundle

    bundle = _train_baseline_bundle_in_memory()
    save_model_bundle_to_db(db, bundle, model_name=model_name)
    return bundle


def analyze_node_metrics(
    db: Session,
    node: Node,
    window_size: int = 10,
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
            "error_rate": m.error_rate,
            "probe_failures": 1.0 if (m.source == "probe" and m.error_rate >= 100.0) else 0.0,
            "container_restarts": m.container_restarts,
        }
        for m in rows
    ]
    features_df = build_feature_dataframe(feature_rows)
    latest_features = features_df.iloc[[-1]].to_numpy()

    bundle = load_model_bundle_from_db(db)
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

    # Deterministic guardrail for severe single-metric spikes (high CPU, memory, latency, or errors)
    snap = feature_rows[-1]
    if not is_anomaly and (
        snap["cpu_percent"] >= 85.0
        or snap["memory_percent"] >= 90.0
        or (snap["app_latency_ms"] is not None and snap["app_latency_ms"] >= 1000.0)
        or (latest.source != "probe" and snap["error_rate"] >= 20.0)
    ):
        is_anomaly = True
        severity = "high" if (snap["cpu_percent"] >= 90.0 or (snap["app_latency_ms"] or 0) >= 2000.0) else "medium"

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
            "model_source": bundle.get("data_source", "DB"),
            "latest_snapshot": feature_rows[-1],
        },
        is_simulated=latest.is_simulated or node.is_simulated,
        detected_at=datetime.now(timezone.utc),
    )
    db.add(event)

    # Cold-start guard: never raise a critical incident for a cold start alone
    is_cold_start = node.probe_status == "SLEEPING/COLD_START" and latest.source == "probe"
    incident_created = False
    incident_id: uuid.UUID | None = None
    if is_anomaly and not is_cold_start:
        existing_open = db.scalar(
            select(Incident).where(
                Incident.node_id == node.id,
                Incident.status.in_(["open", "acknowledged"]),
            )
        )
        if existing_open is None:
            rca_snapshot = dict(feature_rows[-1])
            rca_snapshot["probe_failures"] = node.consecutive_failures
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

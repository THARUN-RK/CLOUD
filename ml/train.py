"""Train IsolationForest + Z-Score baseline on time-ordered telemetry and evaluate on held-out split."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.ml.features import FEATURE_COLUMNS, build_feature_dataframe, zscore_detect  # noqa: E402


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float | int]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "false_positive_rate": round(fpr, 4),
        "tp": int(tp),
        "fp": int(fp),
        "tn": int(tn),
        "fn": int(fn),
    }


def train_and_evaluate(
    data_path: Path,
    artifact_path: Path,
    eval_out_path: Path,
    thresholds_doc_path: Path,
    train_ratio: float = 0.70,
) -> dict:
    df = pd.read_csv(data_path)
    df = df.sort_values("recorded_at").reset_index(drop=True)

    features_df = build_feature_dataframe(df)
    split_idx = int(len(df) * train_ratio)

    X_train_all = features_df.iloc[:split_idx].to_numpy()
    y_train_all = df["label"].iloc[:split_idx].to_numpy()
    normal_mask = y_train_all == 0
    X_train_normal = X_train_all[normal_mask]

    X_test = features_df.iloc[split_idx:].to_numpy()
    y_test = df["label"].iloc[split_idx:].to_numpy()

    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "model",
                IsolationForest(
                    n_estimators=150,
                    contamination=0.02,
                    random_state=42,
                ),
            ),
        ]
    )
    pipeline.fit(X_train_normal)

    # Calibrate severity thresholds from normal training decision_function scores
    train_scores = pipeline.decision_function(X_train_normal)
    p2 = float(np.percentile(train_scores, 2.0))
    p05 = float(np.percentile(train_scores, 0.5))
    thresholds = {
        "anomaly_cutoff": 0.0,
        "medium_cutoff": round(min(-0.03, p2), 4),
        "high_cutoff": round(min(-0.08, p05), 4),
        "critical_cutoff": round(min(-0.14, p05 - 0.06), 4),
    }

    # Evaluate IsolationForest on held-out time-ordered split
    test_scores = pipeline.decision_function(X_test)
    if_preds = (test_scores < thresholds["anomaly_cutoff"]).astype(int)
    if_metrics = compute_metrics(y_test, if_preds)

    # Evaluate Z-score baseline (|z| > 3.0) on held-out time-ordered split
    baseline_mean = np.mean(X_train_normal, axis=0)
    baseline_std = np.std(X_train_normal, axis=0)
    z_preds = np.array(
        [1 if zscore_detect(row, baseline_mean, baseline_std, z_threshold=3.0)[0] else 0 for row in X_test],
        dtype=int,
    )
    z_metrics = compute_metrics(y_test, z_preds)

    bundle = {
        "pipeline": pipeline,
        "feature_columns": FEATURE_COLUMNS,
        "baseline_mean": baseline_mean,
        "baseline_std": baseline_std,
        "thresholds": thresholds,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "data_source": str(df["data_source"].iloc[0]) if "data_source" in df.columns else "UNKNOWN",
    }
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, artifact_path)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_path": str(data_path),
        "data_source": bundle["data_source"],
        "total_samples": int(len(df)),
        "train_samples": int(len(X_train_normal)),
        "held_out_test_samples": int(len(X_test)),
        "held_out_anomalies": int(y_test.sum()),
        "thresholds": thresholds,
        "isolation_forest": if_metrics,
        "z_score_baseline": z_metrics,
    }

    eval_out_path.parent.mkdir(parents=True, exist_ok=True)
    eval_out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    thresholds_doc = f"""# Anomaly Score Severity Thresholds

- **Model**: `IsolationForest(n_estimators=150, contamination=0.02, random_state=42)` with `StandardScaler`
- **Training Data**: {len(X_train_normal)} normal samples from `{data_path}` (`{bundle['data_source']}`)
- **Score Semantics**: `pipeline.decision_function(X)` returns the signed distance to the separating hyperplane; values `< 0.0` are anomalous, and more negative values indicate stronger isolation.

## Calibrated Thresholds
| Severity | Condition on `decision_function` score | Calibration Basis |
|---|---|---|
| Normal / Low (non-anomalous) | `score >= {thresholds['anomaly_cutoff']}` | Standard IsolationForest decision boundary (`0.0`) |
| Low (borderline anomaly) | `{thresholds['medium_cutoff']} <= score < {thresholds['anomaly_cutoff']}` | Between boundary and 2nd percentile of normal train scores |
| Medium | `{thresholds['high_cutoff']} <= score < {thresholds['medium_cutoff']}` | `min(-0.03, p2(train_normal_scores))` |
| High | `{thresholds['critical_cutoff']} <= score < {thresholds['high_cutoff']}` | `min(-0.08, p0.5(train_normal_scores))` |
| Critical | `score < {thresholds['critical_cutoff']}` | `high_cutoff - 0.06` extreme tail |
"""
    thresholds_doc_path.write_text(thresholds_doc, encoding="utf-8")

    print("=== Phase 3 ML Evaluation (Held-out Time-Ordered Split) ===")
    print(f"Data source: {bundle['data_source']} | Train: {len(X_train_normal)} | Test: {len(X_test)} (Anomalies: {int(y_test.sum())})")
    print(f"Thresholds: {thresholds}")
    print(f"IsolationForest : {if_metrics}")
    print(f"Z-Score Baseline: {z_metrics}")
    print(f"Saved model -> {artifact_path}")
    print(f"Saved eval  -> {eval_out_path}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Train IsolationForest & Z-Score baseline.")
    parser.add_argument("--data", default="ml/data/baseline_telemetry.csv")
    parser.add_argument("--artifact", default="ml/artifacts/isolation_forest.joblib")
    parser.add_argument("--eval-out", default="docs/evaluation/phase3_ml_eval.json")
    parser.add_argument("--thresholds-doc", default="docs/evaluation/anomaly_thresholds.md")
    args = parser.parse_args()

    train_and_evaluate(
        data_path=Path(args.data),
        artifact_path=Path(args.artifact),
        eval_out_path=Path(args.eval_out),
        thresholds_doc_path=Path(args.thresholds_doc),
    )


if __name__ == "__main__":
    main()

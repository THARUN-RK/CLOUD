# Anomaly Score Severity Thresholds

- **Model**: `IsolationForest(n_estimators=150, contamination=0.02, random_state=42)` with `StandardScaler`
- **Training Data**: 700 normal samples from `ml\data\baseline_telemetry.csv` (`SIMULATED`)
- **Score Semantics**: `pipeline.decision_function(X)` returns the signed distance to the separating hyperplane; values `< 0.0` are anomalous, and more negative values indicate stronger isolation.

## Calibrated Thresholds
| Severity | Condition on `decision_function` score | Calibration Basis |
|---|---|---|
| Normal / Low (non-anomalous) | `score >= 0.0` | Standard IsolationForest decision boundary (`0.0`) |
| Low (borderline anomaly) | `-0.03 <= score < 0.0` | Between boundary and 2nd percentile of normal train scores |
| Medium | `-0.08 <= score < -0.03` | `min(-0.03, p2(train_normal_scores))` |
| High | `-0.14 <= score < -0.08` | `min(-0.08, p0.5(train_normal_scores))` |
| Critical | `score < -0.14` | `high_cutoff - 0.06` extreme tail |

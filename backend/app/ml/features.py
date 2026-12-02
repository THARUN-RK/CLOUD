"""Shared rolling-window feature engineering for IsolationForest and Z-Score detectors."""

from __future__ import annotations

from typing import Sequence
import numpy as np
import pandas as pd

FEATURE_COLUMNS: list[str] = [
    "cpu_percent",
    "memory_percent",
    "disk_percent",
    "net_rx_bytes",
    "net_tx_bytes",
    "app_latency_ms",
    "error_rate",
    "probe_failures",
    "container_restarts",
    "cpu_roll_mean",
    "cpu_roll_std",
    "mem_roll_mean",
    "mem_roll_std",
    "latency_roll_mean",
    "latency_roll_std",
    "error_roll_mean",
]

ROLLING_WINDOW = 5


def build_feature_dataframe(rows: Sequence[dict] | pd.DataFrame, window: int = ROLLING_WINDOW) -> pd.DataFrame:
    """Compute base + rolling-window features in chronological order."""
    df = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows))
    if df.empty:
        return pd.DataFrame(columns=FEATURE_COLUMNS)

    for col in (
        "cpu_percent",
        "memory_percent",
        "disk_percent",
        "net_rx_bytes",
        "net_tx_bytes",
        "app_latency_ms",
        "error_rate",
        "probe_failures",
        "container_restarts",
    ):
        if col not in df.columns:
            df[col] = 0.0
    df["app_latency_ms"] = df["app_latency_ms"].fillna(20.0).astype(float)
    df["error_rate"] = df["error_rate"].fillna(0.0).astype(float)
    df["probe_failures"] = df["probe_failures"].fillna(0.0).astype(float)
    df["container_restarts"] = df["container_restarts"].fillna(0).astype(float)

    df["cpu_roll_mean"] = df["cpu_percent"].rolling(window=window, min_periods=1).mean()
    df["cpu_roll_std"] = df["cpu_percent"].rolling(window=window, min_periods=1).std().fillna(0.0)
    df["mem_roll_mean"] = df["memory_percent"].rolling(window=window, min_periods=1).mean()
    df["mem_roll_std"] = df["memory_percent"].rolling(window=window, min_periods=1).std().fillna(0.0)
    df["latency_roll_mean"] = df["app_latency_ms"].rolling(window=window, min_periods=1).mean()
    df["latency_roll_std"] = df["app_latency_ms"].rolling(window=window, min_periods=1).std().fillna(0.0)
    df["error_roll_mean"] = df["error_rate"].rolling(window=window, min_periods=1).mean()

    return df[FEATURE_COLUMNS].astype(float)


def classify_severity(anomaly_score: float, thresholds: dict[str, float] | None = None) -> tuple[bool, str]:
    """Classify IsolationForest decision_function score into anomaly flag & severity.

    IsolationForest decision_function(X) returns signed distance to the separating
    hyperplane: negative values indicate anomalies; more negative = more anomalous.
    """
    t = thresholds or {
        "anomaly_cutoff": 0.0,
        "medium_cutoff": -0.05,
        "high_cutoff": -0.12,
        "critical_cutoff": -0.20,
    }
    if anomaly_score >= t["anomaly_cutoff"]:
        return False, "low"
    if anomaly_score < t["critical_cutoff"]:
        return True, "critical"
    if anomaly_score < t["high_cutoff"]:
        return True, "high"
    if anomaly_score < t["medium_cutoff"]:
        return True, "medium"
    return True, "low"


def zscore_detect(
    feature_row: np.ndarray,
    baseline_mean: np.ndarray,
    baseline_std: np.ndarray,
    z_threshold: float = 3.0,
) -> tuple[bool, float, dict[str, float]]:
    """Z-score baseline detector across key telemetry features."""
    safe_std = np.where(baseline_std < 1e-6, 1.0, baseline_std)
    z_vals = np.abs((feature_row - baseline_mean) / safe_std)
    max_z = float(np.max(z_vals))
    per_feature = {
        name: round(float(z), 3)
        for name, z in zip(FEATURE_COLUMNS, z_vals)
        if z > z_threshold
    }
    return max_z > z_threshold, round(max_z, 4), per_feature

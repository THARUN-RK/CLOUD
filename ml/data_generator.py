"""Labelled synthetic telemetry generator for baseline ML training and evaluation.

All generated rows are explicitly labelled is_simulated=True / data_source='SIMULATED'.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd


def generate_dataset(n_samples: int = 1000, seed: int = 42) -> pd.DataFrame:
    """Generate a time-ordered synthetic telemetry dataset with labelled anomalies.

    First 70% is clean/mostly-normal baseline (with rare noise),
    last 30% contains normal periods interspersed with distinct failure windows
    (CPU saturation, memory pressure, latency spike, container restarts)
    for held-out time-ordered evaluation.
    """
    rng = np.random.default_rng(seed)
    start_time = datetime(2026, 11, 1, 0, 0, 0, tzinfo=timezone.utc)

    timestamps = [start_time + timedelta(seconds=10 * i) for i in range(n_samples)]
    t = np.arange(n_samples, dtype=float)

    # Smooth diurnal-like baseline + Gaussian noise
    cpu = 25.0 + 8.0 * np.sin(2 * np.pi * t / 180.0) + rng.normal(0, 2.5, n_samples)
    mem = 52.0 + 4.0 * np.sin(2 * np.pi * t / 300.0) + rng.normal(0, 1.5, n_samples)
    disk = 42.0 + 0.005 * t + rng.normal(0, 0.3, n_samples)
    net_rx = 15000.0 + 2500.0 * np.sin(2 * np.pi * t / 120.0) + rng.normal(0, 800.0, n_samples)
    net_tx = 12000.0 + 2000.0 * np.cos(2 * np.pi * t / 120.0) + rng.normal(0, 600.0, n_samples)
    latency = 22.0 + 3.0 * np.sin(2 * np.pi * t / 90.0) + rng.normal(0, 2.0, n_samples)
    error_rate = np.clip(rng.normal(0.2, 0.2, n_samples), 0.0, 2.0)
    probe_failures = np.zeros(n_samples, dtype=int)
    restarts = np.zeros(n_samples, dtype=int)
    labels = np.zeros(n_samples, dtype=int)  # 0 = normal, 1 = anomaly

    # Inject anomalies strictly in the held-out test window (last 30%)
    split_idx = int(n_samples * 0.70)
    anomaly_windows = [
        (split_idx + 20, split_idx + 45, "cpu_saturation"),
        (split_idx + 80, split_idx + 105, "memory_pressure"),
        (split_idx + 140, split_idx + 165, "latency_spike"),
        (split_idx + 200, split_idx + 220, "container_crash_loop"),
    ]

    for start_i, end_i, kind in anomaly_windows:
        if end_i > n_samples:
            continue
        labels[start_i:end_i] = 1
        length = end_i - start_i
        if kind == "cpu_saturation":
            cpu[start_i:end_i] = rng.uniform(88.0, 99.5, length)
            latency[start_i:end_i] += rng.uniform(40.0, 90.0, length)
        elif kind == "memory_pressure":
            mem[start_i:end_i] = np.linspace(84.0, 97.5, length) + rng.normal(0, 0.5, length)
            latency[start_i:end_i] += rng.uniform(25.0, 60.0, length)
        elif kind == "latency_spike":
            latency[start_i:end_i] = rng.uniform(250.0, 650.0, length)
            error_rate[start_i:end_i] = rng.uniform(15.0, 45.0, length)
            net_rx[start_i:end_i] *= 0.25
        elif kind == "container_crash_loop":
            restarts[start_i:end_i] = np.arange(1, length + 1)
            probe_failures[start_i:end_i] = np.arange(1, length + 1)
            error_rate[start_i:end_i] = rng.uniform(50.0, 100.0, length)
            cpu[start_i:end_i] = rng.uniform(70.0, 95.0, length)
            latency[start_i:end_i] = rng.uniform(400.0, 900.0, length)

    df = pd.DataFrame(
        {
            "recorded_at": [ts.isoformat() for ts in timestamps],
            "cpu_percent": np.clip(cpu, 0.0, 100.0).round(2),
            "memory_percent": np.clip(mem, 0.0, 100.0).round(2),
            "disk_percent": np.clip(disk, 0.0, 100.0).round(2),
            "net_rx_bytes": np.clip(net_rx, 0.0, None).round(2),
            "net_tx_bytes": np.clip(net_tx, 0.0, None).round(2),
            "app_latency_ms": np.clip(latency, 1.0, None).round(2),
            "error_rate": np.clip(error_rate, 0.0, 100.0).round(2),
            "probe_failures": probe_failures,
            "container_restarts": restarts,
            "label": labels,
            "is_simulated": True,
            "data_source": "SIMULATED",
        }
    )
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate labelled SIMULATED baseline telemetry CSV.")
    parser.add_argument("--samples", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default="ml/data/baseline_telemetry.csv")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = generate_dataset(n_samples=args.samples, seed=args.seed)
    df.to_csv(out_path, index=False)
    print(f"Generated {len(df)} SIMULATED rows ({int(df['label'].sum())} anomalies) -> {out_path}")


if __name__ == "__main__":
    main()

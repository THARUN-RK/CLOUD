"""Phase 6 tests: Failure simulation safety gates (--confirm, allowlist) and evaluation math."""

from pathlib import Path
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from evaluate_system import compute_evaluation  # noqa: E402
from simulate_failure import validate_target  # noqa: E402


def test_simulate_failure_requires_confirm_flag():
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "simulate_failure.py"), "--type", "cpu_stress"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "--confirm" in proc.stderr


def test_simulate_failure_rejects_non_sample_container():
    import pytest

    with pytest.raises(ValueError, match="NOT in allowlisted sample containers"):
        validate_target("postgres-main")


def test_compute_evaluation_metrics():
    trace = {
        "is_simulated": True,
        "experiment_started_at": "2026-11-29T00:00:00+00:00",
        "experiment_ended_at": "2026-11-29T00:01:40+00:00",
        "normal_windows": [
            {"ingest_latencies_ms": [10.0, 20.0], "detections": [{"is_anomaly": False}, {"is_anomaly": False}]}
        ],
        "injection_windows": [
            {
                "started_at": "2026-11-29T00:00:10+00:00",
                "ended_at": "2026-11-29T00:00:20+00:00",
                "first_detected_at": "2026-11-29T00:00:12+00:00",
                "resolved_at": "2026-11-29T00:00:18+00:00",
                "ingest_latencies_ms": [15.0, 25.0],
                "detections": [{"is_anomaly": True}, {"is_anomaly": True}],
            }
        ],
    }
    res = compute_evaluation(trace)
    assert res["precision"] == 1.0
    assert res["recall"] == 1.0
    assert res["f1"] == 1.0
    assert res["false_positive_rate"] == 0.0
    assert res["mttd_seconds"] == 2.0
    assert res["mttr_seconds"] == 6.0
    assert res["availability_percent"] == 90.0

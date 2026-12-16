"""Cost optimization, idle-resource detection, and hybrid (Local vs AWS) view service."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session
import yaml

from app.core.config import get_settings
from app.models.metric import Metric
from app.models.node import Node
from app.models.optimization import OptimizationRecommendation


def load_pricing_config() -> dict[str, Any]:
    """Load configurable assumed-pricing YAML."""
    settings = get_settings()
    path = Path(settings.PRICING_CONFIG_PATH)
    if not path.exists():
        return {
            "pricing_label": "assumed pricing",
            "currency": "USD",
            "hours_per_month": 730,
            "tiers": {
                "local_default": {"label": "Local Node (Assumed)", "monthly_cost_usd": 25.0, "downsize_savings_ratio": 0.40},
                "aws_t3_medium": {"label": "AWS EC2 t3.medium (Assumed)", "monthly_cost_usd": 30.37, "downsize_savings_ratio": 0.50},
            },
            "thresholds": {
                "idle_cpu_percent": 15.0,
                "idle_memory_percent": 35.0,
                "underutilized_disk_percent": 25.0,
            },
        }
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def compute_node_utilization(db: Session, node: Node, window_size: int = 50) -> dict[str, Any]:
    """Compute real utilization summary from stored Metric rows for a node."""
    rows = list(
        db.scalars(
            select(Metric)
            .where(Metric.node_id == node.id)
            .order_by(desc(Metric.recorded_at))
            .limit(window_size)
        ).all()
    )
    if not rows:
        return {
            "node_id": str(node.id),
            "node_name": node.name,
            "environment": node.environment,
            "is_simulated": node.is_simulated,
            "sample_count": 0,
            "avg_cpu_percent": None,
            "max_cpu_percent": None,
            "avg_memory_percent": None,
            "max_memory_percent": None,
            "avg_disk_percent": None,
            "is_idle": False,
        }

    cpus = [m.cpu_percent for m in rows]
    mems = [m.memory_percent for m in rows]
    disks = [m.disk_percent for m in rows]
    pricing = load_pricing_config()
    thresholds = pricing.get("thresholds", {})
    idle_cpu = float(thresholds.get("idle_cpu_percent", 15.0))
    idle_mem = float(thresholds.get("idle_memory_percent", 35.0))

    avg_cpu = round(sum(cpus) / len(cpus), 2)
    avg_mem = round(sum(mems) / len(mems), 2)
    avg_disk = round(sum(disks) / len(disks), 2)

    return {
        "node_id": str(node.id),
        "node_name": node.name,
        "environment": node.environment,
        "is_simulated": node.is_simulated or any(m.is_simulated for m in rows),
        "sample_count": len(rows),
        "avg_cpu_percent": avg_cpu,
        "max_cpu_percent": round(max(cpus), 2),
        "avg_memory_percent": avg_mem,
        "max_memory_percent": round(max(mems), 2),
        "avg_disk_percent": avg_disk,
        "is_idle": avg_cpu < idle_cpu and avg_mem < idle_mem,
    }


def analyze_idle_resources(db: Session, node: Node, window_size: int = 50) -> list[OptimizationRecommendation]:
    """Detect idle/underutilized resources and create recommendations (never auto-resize)."""
    summary = compute_node_utilization(db, node, window_size=window_size)
    if summary["sample_count"] == 0:
        return []

    pricing = load_pricing_config()
    thresholds = pricing.get("thresholds", {})
    tiers = pricing.get("tiers", {})
    tier_key = "aws_t3_medium" if node.environment == "aws" else "local_default"
    tier = tiers.get(tier_key, {"monthly_cost_usd": 25.0, "downsize_savings_ratio": 0.4})
    pricing_note = f"{pricing.get('pricing_label', 'assumed pricing')} ({tier.get('label', tier_key)})"

    created: list[OptimizationRecommendation] = []
    avg_cpu = summary["avg_cpu_percent"]
    avg_mem = summary["avg_memory_percent"]
    avg_disk = summary["avg_disk_percent"]

    if avg_cpu is not None and avg_cpu < float(thresholds.get("idle_cpu_percent", 15.0)):
        savings = round(float(tier["monthly_cost_usd"]) * float(tier["downsize_savings_ratio"]), 2)
        rec = OptimizationRecommendation(
            node_id=node.id,
            category="idle_cpu",
            title=f"Low CPU utilization on {node.name} (avg {avg_cpu}%)",
            description=(
                f"Average CPU over last {summary['sample_count']} samples is {avg_cpu}% "
                f"(below {thresholds.get('idle_cpu_percent', 15.0)}%). "
                "Recommendation only: consider downsizing instance tier or consolidating workloads."
            ),
            estimated_monthly_savings_usd=savings,
            assumed_pricing_note=pricing_note,
            is_simulated=summary["is_simulated"],
            status="open",
        )
        db.add(rec)
        created.append(rec)

    if avg_mem is not None and avg_mem < float(thresholds.get("idle_memory_percent", 35.0)):
        savings = round(float(tier["monthly_cost_usd"]) * 0.25, 2)
        rec = OptimizationRecommendation(
            node_id=node.id,
            category="idle_memory",
            title=f"Underutilized memory on {node.name} (avg {avg_mem}%)",
            description=(
                f"Average memory over last {summary['sample_count']} samples is {avg_mem}% "
                f"(below {thresholds.get('idle_memory_percent', 35.0)}%). "
                "Recommendation only: review container memory reservations."
            ),
            estimated_monthly_savings_usd=savings,
            assumed_pricing_note=pricing_note,
            is_simulated=summary["is_simulated"],
            status="open",
        )
        db.add(rec)
        created.append(rec)

    if avg_disk is not None and avg_disk < float(thresholds.get("underutilized_disk_percent", 25.0)):
        rec = OptimizationRecommendation(
            node_id=node.id,
            category="underutilized_disk",
            title=f"Over-provisioned disk on {node.name} (avg {avg_disk}%)",
            description=(
                f"Average disk usage is {avg_disk}% (below {thresholds.get('underutilized_disk_percent', 25.0)}%). "
                "Recommendation only: right-size attached volume on next maintenance window."
            ),
            estimated_monthly_savings_usd=3.50,
            assumed_pricing_note=pricing_note,
            is_simulated=summary["is_simulated"],
            status="open",
        )
        db.add(rec)
        created.append(rec)

    if created:
        db.commit()
        for rec in created:
            db.refresh(rec)
    return created


def build_hybrid_summary(db: Session) -> dict[str, Any]:
    """Build Render vs External Free-Cloud (Koyeb / HF Spaces) node summary."""
    nodes = list(db.scalars(select(Node).order_by(Node.created_at.desc())).all())
    local_nodes = []
    external_nodes = []
    aws_nodes = []
    for n in nodes:
        util = compute_node_utilization(db, n)
        if n.environment == "aws":
            util["aws_verification_status"] = "NOT VERIFIED"
            aws_nodes.append(util)
        elif n.environment == "external" or n.node_type == "EXTERNAL_CLOUD":
            external_nodes.append(util)
        else:
            local_nodes.append(util)

    return {
        "local_count": len(local_nodes),
        "external_count": len(external_nodes),
        "aws_count": len(aws_nodes),
        "external_note": "External free-tier nodes (Koyeb / Hugging Face Spaces) use the same embedded telemetry & /health probe.",
        "aws_verification_note": "AWS EC2 agent telemetry is NOT VERIFIED in this local environment (no AWS credentials).",
        "local_nodes": local_nodes,
        "external_nodes": external_nodes,
        "aws_nodes": aws_nodes,
    }

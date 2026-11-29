"""Cost optimization, utilization summary, and hybrid Local vs AWS routes."""

from datetime import datetime
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.node import Node
from app.models.optimization import OptimizationRecommendation
from app.models.user import User
from app.services.optimization_service import (
    analyze_idle_resources,
    build_hybrid_summary,
    load_pricing_config,
)

router = APIRouter(prefix="/optimization", tags=["optimization"])


class OptimizationAnalyzeRequest(BaseModel):
    node_id: uuid.UUID
    window_size: int = Field(default=50, ge=1, le=500)


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    node_id: uuid.UUID
    category: str
    title: str
    description: str
    estimated_monthly_savings_usd: float
    assumed_pricing_note: str
    is_simulated: bool
    status: str
    created_at: datetime
    updated_at: datetime


class RecommendationStatusUpdate(BaseModel):
    status: Literal["open", "dismissed", "applied"]


@router.get("/pricing")
def get_pricing_table(_: User = Depends(get_current_user)) -> dict:
    """Return the configurable assumed-pricing table."""
    return load_pricing_config()


@router.get("/hybrid-summary")
def get_hybrid_summary(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return Local vs AWS node utilization summary (AWS marked NOT VERIFIED locally)."""
    return build_hybrid_summary(db)


@router.get("/recommendations", response_model=list[RecommendationOut])
def list_recommendations(
    node_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OptimizationRecommendation]:
    stmt = select(OptimizationRecommendation).order_by(desc(OptimizationRecommendation.created_at))
    if node_id is not None:
        stmt = stmt.where(OptimizationRecommendation.node_id == node_id)
    if status_filter is not None:
        stmt = stmt.where(OptimizationRecommendation.status == status_filter)
    return list(db.scalars(stmt).all())


@router.post("/analyze", response_model=list[RecommendationOut])
def run_optimization_analysis(
    payload: OptimizationAnalyzeRequest,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> list[OptimizationRecommendation]:
    """Analyze node utilization for idle resources and generate recommendations (never auto-resizes)."""
    node = db.get(Node, payload.node_id)
    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    return analyze_idle_resources(db=db, node=node, window_size=payload.window_size)


@router.patch("/recommendations/{rec_id}/status", response_model=RecommendationOut)
def update_recommendation_status(
    rec_id: uuid.UUID,
    payload: RecommendationStatusUpdate,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> OptimizationRecommendation:
    rec = db.get(OptimizationRecommendation, rec_id)
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found")
    rec.status = payload.status
    db.commit()
    db.refresh(rec)
    return rec

"""Pydantic v2 schemas for anomaly detection."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class AnomalyAnalyzeRequest(BaseModel):
    node_id: uuid.UUID
    window_size: int = Field(default=10, ge=1, le=200)


class AnomalyEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    node_id: uuid.UUID
    metric_id: uuid.UUID | None
    detector: str
    anomaly_score: float
    severity: str
    is_anomaly: bool
    details: dict[str, Any] | None
    is_simulated: bool
    detected_at: datetime
    created_at: datetime


class AnomalyAnalyzeResponse(BaseModel):
    anomaly: AnomalyEventOut
    z_score_anomaly: bool
    z_score_max: float
    incident_created: bool
    incident_id: uuid.UUID | None = None


class AnomalyStatisticsOut(BaseModel):
    total_events: int
    total_anomalies: int
    anomaly_rate: float
    by_severity: dict[str, int]
    avg_score: float | None

"""Pydantic v2 schemas for Incidents, Timeline, and Root Cause Analysis."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class IncidentTimelineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    actor_id: uuid.UUID | None
    event_type: str
    message: str
    metadata_json: dict[str, Any] | None
    created_at: datetime


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    node_id: uuid.UUID
    title: str
    description: str | None
    status: str
    severity: str
    root_cause_rule: str | None
    root_cause_confidence: float | None
    root_cause_evidence: dict[str, Any] | None
    acknowledged_by: uuid.UUID | None
    resolved_by: uuid.UUID | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class IncidentDetailOut(IncidentOut):
    timeline: list[IncidentTimelineOut] = []


class RCAResultOut(BaseModel):
    incident_id: uuid.UUID
    rule_id: str
    rule_name: str
    rule_match_score: float
    score_type: str = "rule_match_score"
    evidence: dict[str, Any]
    recommended_action: str


class IncidentTransitionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)

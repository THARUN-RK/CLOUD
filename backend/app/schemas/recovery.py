"""Pydantic v2 schemas for Self-Healing Recovery Actions."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class RecoveryProposeRequest(BaseModel):
    node_id: uuid.UUID
    incident_id: uuid.UUID | None = None
    target_container: str = Field(min_length=1, max_length=128)
    action_type: str = Field(default="restart_container", max_length=64)
    is_simulated: bool = False


class RecoveryActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID | None
    node_id: uuid.UUID
    target_container: str
    action_type: str
    status: str
    proposed_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    retry_count: int
    duration_ms: int | None
    result_message: str | None
    is_simulated: bool
    created_at: datetime
    updated_at: datetime

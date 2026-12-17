"""Cloud Account Integrations API routes (encrypted credentials at rest)."""

from dataclasses import asdict
from datetime import datetime, timezone
import json
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.security import decrypt_credentials, encrypt_credentials
from app.db.session import get_db
from app.models.integration import CloudIntegration
from app.models.user import User
from app.providers.registry import ADAPTER_REGISTRY, get_adapter

router = APIRouter(prefix="/integrations", tags=["integrations"])


class IntegrationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    provider: str = Field(min_length=2, max_length=32)
    auth_method: str = Field(default="api_token", max_length=64)
    credentials: dict[str, Any] = Field(default_factory=dict)


class IntegrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    provider: str
    auth_method: str
    status: str
    permissions_summary: dict[str, Any] | None
    last_checked_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


@router.get("/providers")
def list_supported_providers(_: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    """List all supported cloud providers, capabilities, auth methods, and least-privilege permissions."""
    return [asdict(adapter.capabilities) for adapter in ADAPTER_REGISTRY.values()]


@router.get("", response_model=list[IntegrationOut])
def list_integrations(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CloudIntegration]:
    """List configured cloud integrations (credentials are never returned)."""
    return list(db.scalars(select(CloudIntegration).order_by(CloudIntegration.created_at.desc())).all())


@router.post("", response_model=IntegrationOut, status_code=status.HTTP_201_CREATED)
def create_integration(
    payload: IntegrationCreate,
    current_user: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> CloudIntegration:
    """Encrypt and store a cloud integration, then validate credentials via its adapter."""
    adapter = get_adapter(payload.provider)
    if adapter is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported provider '{payload.provider}'")

    existing = db.scalar(select(CloudIntegration).where(CloudIntegration.name == payload.name))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Integration '{payload.name}' already exists")

    check = adapter.validate_credentials(payload.credentials)
    now = datetime.now(timezone.utc)

    integration = CloudIntegration(
        name=payload.name,
        provider=payload.provider.lower(),
        auth_method=payload.auth_method,
        encrypted_credentials=encrypt_credentials(json.dumps(payload.credentials)),
        status=check.status,
        permissions_summary={
            "checked": check.permissions_checked,
            "required": adapter.capabilities.least_privilege_permissions,
            "supports_restart": adapter.capabilities.supports_restart,
        },
        last_checked_at=now,
        last_error=None if check.status == "CONNECTED" else check.message,
        created_by=current_user.id,
    )
    db.add(integration)
    db.commit()
    db.refresh(integration)
    return integration


@router.post("/{integration_id}/test", response_model=IntegrationOut)
def test_integration(
    integration_id: uuid.UUID,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> CloudIntegration:
    """Re-verify stored cloud integration credentials."""
    integration = db.get(CloudIntegration, integration_id)
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    adapter = get_adapter(integration.provider)
    if adapter is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported provider")

    creds = json.loads(decrypt_credentials(integration.encrypted_credentials))
    check = adapter.validate_credentials(creds)
    integration.status = check.status
    integration.last_checked_at = datetime.now(timezone.utc)
    integration.last_error = None if check.status == "CONNECTED" else check.message
    db.commit()
    db.refresh(integration)
    return integration


@router.post("/{integration_id}/discover")
def discover_integration_resources(
    integration_id: uuid.UUID,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Discover cloud workloads/services from a connected integration."""
    integration = db.get(CloudIntegration, integration_id)
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    adapter = get_adapter(integration.provider)
    if adapter is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported provider")

    creds = json.loads(decrypt_credentials(integration.encrypted_credentials))
    items = adapter.discover_resources(creds)
    return {
        "integration_id": str(integration.id),
        "provider": integration.provider,
        "status": integration.status,
        "discovered": [asdict(item) for item in items],
    }


@router.delete("/{integration_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_integration(
    integration_id: uuid.UUID,
    _: User = Depends(require_roles("admin", "operator")),
    db: Session = Depends(get_db),
) -> None:
    """Disconnect and delete a cloud integration and its encrypted credentials."""
    integration = db.get(CloudIntegration, integration_id)
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")
    db.delete(integration)
    db.commit()

"""Response schemas for SRMF config endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class ConfigResponse(BaseModel):
    key: str
    data: dict
    updated_at: datetime


class AuditLogEntry(BaseModel):
    id: uuid.UUID
    config_key: str
    patch: dict
    snapshot_before: str
    snapshot_after: str
    changed_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}

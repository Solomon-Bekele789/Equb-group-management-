"""Pydantic schemas for the Documents module (B15)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    """Single document metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    group_id: uuid.UUID | None
    kind: str
    original_name: str | None
    mime: str
    size_bytes: int
    sha256: str
    uploaded_by: uuid.UUID
    created_at: datetime


class DocumentUrlResponse(BaseModel):
    """Signed URL for document download."""

    url: str
    expires_in_seconds: int = 60


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]

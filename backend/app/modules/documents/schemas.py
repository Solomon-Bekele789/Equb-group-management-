"""Pydantic schemas for Documents module B15 (D03 B15)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from app.core.schemas import ApiModel

DocumentKind = Literal[
    "payment_evidence",
    "payout_evidence",
    "expense_evidence",
    "meeting_minutes",
    "group_agreement",
    "receipt_pdf",
    "report",
    "avatar",
]

UploadableDocumentKind = Literal[
    "payment_evidence",
    "payout_evidence",
    "expense_evidence",
    "meeting_minutes",
    "group_agreement",
]


class DocumentResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID | None = None
    kind: str
    original_name: str | None = None
    mime: str
    size_bytes: int
    sha256: str
    uploaded_by: uuid.UUID
    created_at: datetime


class DocumentUrlResponse(ApiModel):
    document_id: uuid.UUID
    url: str
    expires_in: int
    expires_at: datetime


class AvatarUploadResponse(ApiModel):
    document: DocumentResponse
    avatar_url: str

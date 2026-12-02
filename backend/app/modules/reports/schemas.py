"""Pydantic schemas for Reports & Exports module B16 (D03 B16)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.core.schemas import ApiModel

ReportFormat = Literal["json", "pdf", "xlsx"]
ReportJobStatus = Literal["queued", "running", "completed", "failed"]


class ReportPayloadResponse(ApiModel):
    report_type: str
    group_id: uuid.UUID
    group_name: str
    currency: str
    generated_at: datetime
    columns: list[str]
    rows: list[dict[str, Any]]
    summary: dict[str, Any] = Field(default_factory=dict)


class ReportJobResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    requested_by: uuid.UUID
    type: str
    params: dict[str, Any]
    format: ReportFormat
    status: ReportJobStatus
    document_id: uuid.UUID | None = None
    download_url: str | None = None
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None

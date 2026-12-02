"""Schemas for Audit Logs module B19 (D03 B19, D06 §11)."""

import uuid
from datetime import datetime
from typing import Any

from app.core.schemas import ApiModel


class AuditLogResponse(ApiModel):
    id: int
    group_id: uuid.UUID | None = None
    actor_user_id: uuid.UUID | None = None
    actor_role: str | None = None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None = None
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    ip: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    created_at: datetime


class AuditLogPage(ApiModel):
    items: list[AuditLogResponse]
    next_cursor: str | None = None
    has_more: bool = False

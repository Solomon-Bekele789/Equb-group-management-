"""Pydantic schemas for Notifications module B12 (D03 B12)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.core.schemas import ApiModel


class NotificationResponse(ApiModel):
    id: uuid.UUID
    user_id: uuid.UUID
    group_id: uuid.UUID | None = None
    category: str
    type: str
    template_key: str
    params: dict[str, Any]
    read_at: datetime | None = None
    created_at: datetime


class UnreadCountResponse(ApiModel):
    unread_count: int

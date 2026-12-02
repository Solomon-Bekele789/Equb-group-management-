"""Pydantic schemas for Offline Mobile Sync B20 (D03 B20)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.core.schemas import ApiModel

SyncChangeStatus = Literal["applied", "duplicate", "rejected"]


class SyncTombstone(ApiModel):
    resource_type: str
    id: uuid.UUID
    deleted_at: datetime


class SyncUpsertsBundle(ApiModel):
    groups: list[dict[str, Any]] = Field(default_factory=list)
    memberships: list[dict[str, Any]] = Field(default_factory=list)
    rounds: list[dict[str, Any]] = Field(default_factory=list)
    obligations: list[dict[str, Any]] = Field(default_factory=list)
    payments: list[dict[str, Any]] = Field(default_factory=list)
    announcements: list[dict[str, Any]] = Field(default_factory=list)
    meetings: list[dict[str, Any]] = Field(default_factory=list)
    polls: list[dict[str, Any]] = Field(default_factory=list)
    notifications: list[dict[str, Any]] = Field(default_factory=list)


class SyncSinceResponse(ApiModel):
    cursor: str
    server_time: datetime
    upserts: SyncUpsertsBundle
    tombstones: list[SyncTombstone] = Field(default_factory=list)


class SyncChangeItem(ApiModel):
    op_id: uuid.UUID
    type: str = Field(min_length=2, max_length=64)
    client_timestamp: datetime
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncChangesRequest(ApiModel):
    items: list[SyncChangeItem] = Field(min_length=1, max_length=20)


class SyncChangeItemResult(ApiModel):
    op_id: uuid.UUID
    type: str
    status: SyncChangeStatus
    error_code: str | None = None
    message: str | None = None
    result: dict[str, Any] | None = None


class SyncChangesResponse(ApiModel):
    results: list[SyncChangeItemResult]

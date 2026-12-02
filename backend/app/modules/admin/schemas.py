"""Pydantic schemas for Platform Admin B22 (D03 B22)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.core.schemas import ApiModel

AdminUserStatusFilter = Literal["active", "disabled"]


class AdminUserItem(ApiModel):
    id: uuid.UUID
    display_name: str
    language: str
    is_platform_admin: bool
    status: Literal["active", "disabled"]
    created_at: datetime
    disabled_at: datetime | None = None


class AdminGroupItem(ApiModel):
    id: uuid.UUID
    group_no: str
    name: str
    status: str
    member_count: int
    created_at: datetime


class AdminGroupSuspendRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=500)


class AdminStatsResponse(ApiModel):
    total_users: int
    active_users: int
    disabled_users: int
    total_groups: int
    active_groups: int
    suspended_groups: int
    completed_groups: int
    archived_groups: int
    total_memberships: int


class FeatureFlagResponse(ApiModel):
    key: str
    enabled: bool
    config: dict[str, Any] | None = None


class FeatureFlagPatchRequest(ApiModel):
    enabled: bool | None = None
    config: dict[str, Any] | None = None


class AppConfigItemResponse(ApiModel):
    key: str
    value: dict[str, Any]


class AppConfigPatchRequest(ApiModel):
    value: dict[str, Any]

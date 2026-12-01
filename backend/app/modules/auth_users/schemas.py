"""Schemas for Auth and Users module B02 (D03 B02, D06 §4)."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.core.schemas import ApiModel

_E164_PHONE = re.compile(r"^\+[1-9]\d{6,14}$")


class UserResponse(ApiModel):
    id: uuid.UUID
    display_name: str
    email: str | None = None
    phone: str | None = None
    phone_verified: bool = False
    language: str = "en"
    calendar: str = "gregorian"
    avatar_url: str | None = None
    is_platform_admin: bool = False
    created_at: datetime


class UserUpdateRequest(ApiModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    phone: str | None = None
    language: Literal["en", "am"] | None = None
    calendar: Literal["gregorian", "ethiopian"] | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None and not _E164_PHONE.match(v.strip()):
            raise ValueError("Phone number must be in E.164 format (e.g. +251911223344)")
        return v.strip() if v else None


class DeviceRegisterRequest(ApiModel):
    platform: Literal["android", "ios", "web"]
    token: str = Field(min_length=1, max_length=512)
    app_version: str | None = Field(default=None, max_length=32)


class DeviceResponse(ApiModel):
    id: uuid.UUID
    platform: str
    token: str
    app_version: str | None = None
    last_seen_at: datetime | None = None
    created_at: datetime


class NotificationPreferenceItem(ApiModel):
    category: str
    push: bool = True
    sms: bool = False
    in_app: bool = True


class NotificationPreferencesResponse(ApiModel):
    preferences: list[NotificationPreferenceItem]


class NotificationPreferencesUpdateRequest(ApiModel):
    preferences: list[NotificationPreferenceItem]


class UserGroupMembershipResponse(ApiModel):
    group_id: uuid.UUID
    group_no: str
    group_name: str
    role: str
    status: str
    member_no: int
    payout_position: int | None = None


class UserExportData(ApiModel):
    profile: UserResponse
    memberships: list[UserGroupMembershipResponse]
    devices: list[DeviceResponse]
    notification_preferences: list[NotificationPreferenceItem]
    exported_at: datetime

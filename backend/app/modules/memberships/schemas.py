"""Schemas for Memberships module B04 (D03 B04, D06 §4)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator

from app.core.schemas import ApiModel

_E164_PHONE = re.compile(r"^\+[1-9]\d{6,14}$")
MembershipRole = Literal["owner", "treasurer", "secretary", "member", "auditor"]
MembershipStatus = Literal["pending", "active", "suspended", "removed", "left"]


class MemberRegisterRequest(ApiModel):
    display_name: str = Field(min_length=2, max_length=80)
    phone: str | None = None
    role: MembershipRole = "member"

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None and not _E164_PHONE.match(v.strip()):
            raise ValueError("Phone number must be in E.164 format")
        return v.strip() if v else None


class MemberUpdateRequest(ApiModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    phone: str | None = None
    role: MembershipRole | None = None
    version: int


class MemberResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    user_id: uuid.UUID | None = None
    member_no: int
    display_name: str
    phone: str | None = None
    role: MembershipRole
    status: MembershipStatus
    payout_position: int | None = None
    joined_at: datetime | None = None
    version: int
    created_at: datetime


class FinancialSummaryResponse(ApiModel):
    member_id: uuid.UUID
    display_name: str
    member_no: int
    role: str
    status: str
    payout_position: int | None = None
    total_contributions: str = "0.00"
    total_penalties: str = "0.00"
    outstanding_balance: str = "0.00"
    missed_payments_count: int = 0


class MemberReplaceRequest(ApiModel):
    new_user_id: uuid.UUID | None = None
    new_display_name: str = Field(min_length=2, max_length=80)
    new_phone: str | None = None
    transfer_arrears: bool = False


class MemberRemoveRequest(ApiModel):
    reason: str | None = Field(default=None, max_length=500)
    settle_arrears: Literal["acknowledge"] | None = None
    require_approval: bool = False


class InvitationCreateRequest(ApiModel):
    role_on_join: MembershipRole = "member"
    membership_id: uuid.UUID | None = None
    expires_in_days: int = Field(default=7, ge=1, le=30)
    max_uses: int = Field(default=1, ge=1, le=500)


class InvitationResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    code: str
    role_on_join: str
    membership_id: uuid.UUID | None = None
    expires_at: datetime | None = None
    max_uses: int | None = None
    use_count: int
    revoked_at: datetime | None = None
    created_at: datetime


class InvitationPreviewResponse(ApiModel):
    group_id: uuid.UUID
    group_name: str
    member_count: int
    role_on_join: str


class JoinRequestCreate(ApiModel):
    message: str | None = Field(default=None, max_length=500)


class JoinRequestRejectRequest(ApiModel):
    comment: str | None = Field(default=None, min_length=5, max_length=500)


class JoinRequestResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    user_id: uuid.UUID
    message: str | None = None
    status: str
    created_at: datetime

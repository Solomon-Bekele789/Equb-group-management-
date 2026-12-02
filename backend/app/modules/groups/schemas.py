"""Schemas for Groups and Settings module B03 (D03 B03, D06 §4)."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from app.core.money import Money, PositiveMoney
from app.core.schemas import ApiModel

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

GroupStatus = Literal["draft", "active", "suspended", "completed", "archived"]
Frequency = Literal["weekly", "biweekly", "monthly", "custom_days"]
ScheduleCalendar = Literal["gregorian", "ethiopian"]
PayoutMethod = Literal["fixed_rotation", "random_draw"]


class GroupCreateRequest(ApiModel):
    name: str = Field(min_length=3, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    contribution_amount: PositiveMoney
    frequency: Frequency
    interval_days: int | None = Field(default=None, ge=1, le=365)
    schedule_calendar: ScheduleCalendar = "gregorian"
    rounds_total: int = Field(ge=2, le=500)
    start_date: date
    due_offset_days: int = Field(default=0, ge=0, le=30)
    grace_days: int = Field(default=0, ge=0, le=14)
    payout_method: PayoutMethod
    currency: str = Field(default="ETB", min_length=3, max_length=3)
    timezone: str = "Africa/Addis_Ababa"

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        upper = v.strip().upper()
        if not _CURRENCY_RE.fullmatch(upper):
            raise ValueError("currency must be a 3-letter ISO 4217 code")
        return upper

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown IANA timezone: {v}") from exc
        return v

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.frequency == "custom_days" and self.interval_days is None:
            raise ValueError("interval_days is required when frequency is custom_days")
        if self.frequency != "custom_days" and self.interval_days is not None:
            raise ValueError("interval_days can only be set when frequency is custom_days")
        return self


class GroupUpdateRequest(ApiModel):
    name: str | None = Field(default=None, min_length=3, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    due_offset_days: int | None = Field(default=None, ge=0, le=30)
    grace_days: int | None = Field(default=None, ge=0, le=14)
    version: int


class GroupSettingsResponse(ApiModel):
    group_id: uuid.UUID
    penalty_enabled: bool = False
    penalty_type: str | None = None
    penalty_value: Decimal | None = None
    penalty_cap: Decimal | None = None
    penalty_recurring: bool = False
    allow_partial_payments: bool = True
    payout_requires_full_collection: bool = True
    payout_deduction_type: str = "none"
    payout_deduction_value: Decimal = Decimal("0.00")
    require_reconciliation_on_close: bool = True
    reminder_days: list[int] = Field(default_factory=lambda: [3, 1, 0])
    voting_required_for_rule_changes: bool = False
    quorum_percent: int = 50
    approval_threshold_percent: int = 50
    allow_member_join_requests: bool = True
    sms_enabled: bool = False
    version: int


class GroupSettingsUpdateRequest(ApiModel):
    penalty_enabled: bool | None = None
    penalty_type: Literal["fixed", "percentage"] | None = None
    penalty_value: Money | None = None
    penalty_cap: Money | None = None
    penalty_recurring: bool | None = None
    allow_partial_payments: bool | None = None
    payout_requires_full_collection: bool | None = None
    payout_deduction_type: Literal["none", "fixed", "percentage"] | None = None
    payout_deduction_value: Money | None = None
    require_reconciliation_on_close: bool | None = None
    reminder_days: list[int] | None = None

    @field_validator("reminder_days")
    @classmethod
    def validate_reminder_days(cls, v: list[int] | None) -> list[int] | None:
        if v is not None:
            for d in v:
                if d < 0 or d > 30:
                    raise ValueError("reminder_days values must be between 0 and 30")
        return v

    voting_required_for_rule_changes: bool | None = None
    quorum_percent: int | None = Field(default=None, ge=1, le=100)
    approval_threshold_percent: int | None = Field(default=None, ge=1, le=100)
    allow_member_join_requests: bool | None = None
    sms_enabled: bool | None = None
    version: int


class ApprovalPolicyItem(ApiModel):
    action: str
    required_count: int = Field(ge=1, le=5)
    approver_roles: list[str]


class ApprovalPoliciesResponse(ApiModel):
    policies: list[ApprovalPolicyItem]


class ApprovalPoliciesUpdateRequest(ApiModel):
    policies: list[ApprovalPolicyItem]


class GroupResponse(ApiModel):
    id: uuid.UUID
    group_no: str
    name: str
    description: str | None = None
    status: GroupStatus
    currency: str
    timezone: str
    contribution_amount: Decimal
    frequency: Frequency
    interval_days: int | None = None
    schedule_calendar: ScheduleCalendar
    rounds_total: int
    start_date: date
    due_offset_days: int
    grace_days: int
    payout_method: PayoutMethod
    created_by: uuid.UUID
    activated_at: datetime | None = None
    completed_at: datetime | None = None
    archived_at: datetime | None = None
    version: int
    created_at: datetime
    settings: GroupSettingsResponse | None = None


class PayoutOrderItem(ApiModel):
    membership_id: uuid.UUID
    member_no: int
    display_name: str
    phone: str | None = None
    payout_position: int | None = None


class PayoutOrderResponse(ApiModel):
    group_id: uuid.UUID
    payout_method: PayoutMethod
    is_complete: bool
    order: list[PayoutOrderItem]


class PayoutOrderUpdateRequest(ApiModel):
    member_ids: list[uuid.UUID]


class DrawResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    executed_by: uuid.UUID
    executed_at: datetime
    result: dict[str, Any]
    result_hash: str
    created_at: datetime

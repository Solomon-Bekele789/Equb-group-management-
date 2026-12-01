"""Pydantic schemas for Rounds and Obligations module B06 (D03 B06, D06 §2, §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.core.errors import AppError, ErrorCode
from app.core.money import Money

RoundStatus = Literal["scheduled", "open", "closed"]
ObligationStatus = Literal["open", "paid", "cancelled"]
PaymentState = Literal["pending", "partial", "paid", "late", "overdue", "cancelled"]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class RoundRecipient(ApiModel):
    membership_id: uuid.UUID
    member_no: int
    display_name: str


class RoundResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    round_no: int
    status: RoundStatus
    opens_on: date
    due_on: date
    grace_ends_on: date
    recipient: RoundRecipient | None = None
    rules_snapshot: dict[str, Any] | None = None
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    closed_by: uuid.UUID | None = None
    close_override: bool = False
    version: int
    obligations_count: int = 0
    total_expected: Money = Decimal("0.00")
    total_verified: Money = Decimal("0.00")
    total_outstanding: Money = Decimal("0.00")


class RoundScheduleItem(ApiModel):
    round_id: uuid.UUID
    round_no: int
    status: RoundStatus
    opens_on: date
    due_on: date
    grace_ends_on: date
    recipient: RoundRecipient | None = None


class RoundUpdateRequest(ApiModel):
    opens_on: date | None = None
    due_on: date | None = None
    grace_ends_on: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> RoundUpdateRequest:
        if self.opens_on is not None and self.due_on is not None and self.due_on < self.opens_on:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="due_on cannot be earlier than opens_on.",
            )
        if (
            self.due_on is not None
            and self.grace_ends_on is not None
            and self.grace_ends_on < self.due_on
        ):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="grace_ends_on cannot be earlier than due_on.",
            )
        return self


class RoundCloseRequest(ApiModel):
    override: bool = False
    override_reason: str | None = None


class ObligationResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    round_id: uuid.UUID
    round_no: int
    membership_id: uuid.UUID
    member_no: int
    display_name: str
    base_amount: Money
    penalty_amount: Money
    verified_amount: Money
    outstanding_amount: Money
    status: ObligationStatus
    payment_state: PaymentState
    due_on: date
    grace_ends_on: date
    paid_at: datetime | None = None
    version: int

"""Pydantic schemas for Payments & Receipts module B07 (D03 B07)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.money import Money, PositiveMoney
from app.core.schemas import ApiModel
from app.modules.ledger.schemas import PaymentMethod

PaymentStatus = Literal["submitted", "verified", "rejected", "reversed"]


class PaymentSubmitRequest(ApiModel):
    amount: PositiveMoney
    method: PaymentMethod
    paid_on: date
    reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)
    recorded_for_member: bool = False

    @model_validator(mode="after")
    def _validate_non_cash_ref(self) -> PaymentSubmitRequest:
        if self.method != "cash" and (not self.reference or len(self.reference.strip()) < 3):
            raise ValueError("Non-cash payments require a reference of at least 3 characters.")
        if self.reference is not None:
            self.reference = self.reference.strip() or None
        return self


class PaymentUpdateRequest(ApiModel):
    amount: PositiveMoney | None = None
    method: PaymentMethod | None = None
    paid_on: date | None = None
    reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)


class PaymentRejectRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=500)


class PaymentLinkDocumentsRequest(ApiModel):
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=5)


class PaymentReverseRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=500)


class PaymentResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    obligation_id: uuid.UUID
    membership_id: uuid.UUID
    member_no: int
    member_name: str
    amount: Money
    principal_amount: Money
    penalty_amount: Money
    method: str
    paid_on: date
    reference: str | None = None
    status: PaymentStatus
    submitted_by: uuid.UUID
    recorded_for_member: bool
    verified_by: uuid.UUID | None = None
    verified_at: datetime | None = None
    rejected_by: uuid.UUID | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    reversed_at: datetime | None = None
    note: str | None = None
    version: int
    created_at: datetime
    receipt_id: uuid.UUID | None = None
    receipt_no: str | None = None
    document_ids: list[uuid.UUID] = Field(default_factory=list)


class ReceiptResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    payment_id: uuid.UUID
    receipt_no: str
    issued_at: datetime
    issued_by: uuid.UUID
    amount: Money
    principal_amount: Money
    penalty_amount: Money
    method: str
    paid_on: date
    reference: str | None = None
    member_no: int
    member_name: str
    round_no: int
    group_name: str
    currency: str

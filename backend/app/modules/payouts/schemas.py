"""Pydantic schemas for Payouts module B09 (D03 B09, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.money import Money
from app.core.schemas import ApiModel
from app.modules.ledger.schemas import PaymentMethod

PayoutStatus = Literal["pending", "approved", "completed", "cancelled"]


class PayoutPrepareRequest(ApiModel):
    note: str | None = Field(default=None, max_length=500)


class PayoutCompleteRequest(ApiModel):
    paid_on: date
    method: PaymentMethod
    reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _validate_non_cash_ref(self) -> PayoutCompleteRequest:
        if self.method != "cash" and (not self.reference or len(self.reference.strip()) < 3):
            raise ValueError("Non-cash payouts require a reference of at least 3 characters.")
        if self.reference is not None:
            self.reference = self.reference.strip() or None
        return self


class PayoutCancelRequest(ApiModel):
    reason: str | None = Field(default=None, max_length=500)


class PayoutResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    round_id: uuid.UUID
    round_no: int
    recipient_membership_id: uuid.UUID
    recipient_member_no: int
    recipient_name: str
    gross_amount: Money
    deduction_amount: Money
    net_amount: Money
    status: PayoutStatus
    prepared_by: uuid.UUID
    approved_at: datetime | None = None
    approval_request_id: uuid.UUID | None = None
    paid_on: date | None = None
    method: str | None = None
    reference: str | None = None
    completed_by: uuid.UUID | None = None
    completed_at: datetime | None = None
    note: str | None = None
    version: int
    created_at: datetime
    document_ids: list[uuid.UUID] = Field(default_factory=list)


class PayoutPreviewResponse(ApiModel):
    round_id: uuid.UUID
    round_no: int
    group_id: uuid.UUID
    recipient_membership_id: uuid.UUID | None = None
    recipient_member_no: int | None = None
    recipient_name: str | None = None
    recipient_eligible: bool
    payout_requires_full_collection: bool
    collection_complete: bool
    unpaid_obligations_count: int
    gross_amount: Money
    deduction_type: str
    deduction_value: Money
    deduction_amount: Money
    net_amount: Money
    can_prepare: bool
    existing_payout: PayoutResponse | None = None

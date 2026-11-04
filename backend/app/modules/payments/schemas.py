"""Pydantic schemas for Payments & Receipts module B07 (D03 B07, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PaymentSubmitRequest(BaseModel):
    """POST /obligations/{id}/payments request body."""

    amount: Decimal = Field(gt=Decimal("0"), decimal_places=2)
    method: str = Field(pattern=r"^(cash|bank_transfer|mobile_money)$")
    paid_on: date
    reference: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[\w\-/]+$")
    note: str | None = Field(default=None, max_length=500)


class PaymentUpdateRequest(BaseModel):
    """PATCH /payments/{id}: update while submitted."""

    amount: Decimal | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    method: str | None = Field(default=None, pattern=r"^(cash|bank_transfer|mobile_money)$")
    paid_on: date | None = None
    reference: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[\w\-/]+$")
    note: str | None = Field(default=None, max_length=500)


class PaymentRejectRequest(BaseModel):
    """POST /payments/{id}/reject request body."""

    reason: str = Field(min_length=5, max_length=500)


class PaymentResponse(BaseModel):
    """Single payment response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    group_id: uuid.UUID
    obligation_id: uuid.UUID
    membership_id: uuid.UUID
    amount: Decimal
    principal_amount: Decimal
    penalty_amount: Decimal
    method: str
    paid_on: date
    reference: str | None
    status: str
    submitted_by: uuid.UUID
    recorded_for_member: bool
    verified_by: uuid.UUID | None
    verified_at: datetime | None
    rejected_by: uuid.UUID | None
    rejected_at: datetime | None
    rejection_reason: str | None
    reversed_at: datetime | None
    note: str | None
    version: int
    created_at: datetime


class PaymentListResponse(BaseModel):
    items: list[PaymentResponse]
    next_cursor: uuid.UUID | None = None


class ReceiptResponse(BaseModel):
    """Receipt issued after payment verification."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    group_id: uuid.UUID
    payment_id: uuid.UUID
    receipt_no: str
    issued_at: datetime
    issued_by: uuid.UUID


class PaymentVerifyResponse(BaseModel):
    """Response returned upon successful payment verification."""

    payment: PaymentResponse
    receipt: ReceiptResponse


class LinkDocumentsRequest(BaseModel):
    """POST /payments/{id}/documents request body."""

    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=5)

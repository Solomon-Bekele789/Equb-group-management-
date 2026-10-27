"""Pydantic schemas for the Ledger module (B10a)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class OpeningBalanceRequest(BaseModel):
    """POST /groups/{id}/ledger/opening-balance request body."""

    amount: Decimal = Field(gt=Decimal("0"), decimal_places=2)
    method: str = Field(pattern=r"^(cash|bank_transfer|mobile_money)$")
    occurred_on: date
    memo: str | None = Field(default=None, max_length=500)


class LedgerEntryResponse(BaseModel):
    """Single ledger entry (D03 B10)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    group_id: uuid.UUID
    entry_no: int
    type: str
    direction: str
    amount: Decimal
    method: str
    occurred_on: date
    round_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    payment_id: uuid.UUID | None = None
    payout_id: uuid.UUID | None = None
    reference: str | None = None
    memo: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    prev_hash: str
    entry_hash: str


class LedgerListResponse(BaseModel):
    """Paginated ledger entries."""

    items: list[LedgerEntryResponse]
    next_cursor: uuid.UUID | None = None


class CashbookResponse(BaseModel):
    """GET /groups/{id}/cashbook response."""

    opening_balance: Decimal
    total_in: Decimal
    total_out: Decimal
    closing_balance: Decimal

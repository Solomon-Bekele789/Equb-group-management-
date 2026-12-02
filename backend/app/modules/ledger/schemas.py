"""Pydantic schemas for Ledger module B10 (D03 B10, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.money import Money, PositiveMoney
from app.core.schemas import ApiModel

LedgerEntryType = Literal[
    "opening_balance",
    "contribution",
    "penalty",
    "payout",
    "fee",
    "expense",
    "adjustment",
    "reversal",
]
LedgerDirection = Literal["in", "out"]
PaymentMethod = Literal["cash", "bank_transfer", "mobile_money"]


class LedgerEntryResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    entry_no: int
    type: str
    direction: str
    amount: Money
    method: str
    occurred_on: date
    round_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    payment_id: uuid.UUID | None = None
    payout_id: uuid.UUID | None = None
    expense_id: uuid.UUID | None = None
    penalty_id: uuid.UUID | None = None
    reverses_entry_id: uuid.UUID | None = None
    reference: str | None = None
    memo: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    prev_hash: str
    entry_hash: str


class OpeningBalanceRequest(ApiModel):
    amount: PositiveMoney
    method: PaymentMethod
    occurred_on: date | None = None
    reference: str | None = Field(default=None, max_length=120)
    memo: str | None = Field(default=None, max_length=500)


class LedgerAdjustmentRequest(ApiModel):
    direction: LedgerDirection
    amount: PositiveMoney
    method: PaymentMethod
    occurred_on: date | None = None
    reference: str | None = Field(default=None, max_length=120)
    memo: str = Field(min_length=3, max_length=500)


class LedgerReverseRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=500)


class MethodBalanceResponse(ApiModel):
    method: PaymentMethod
    total_in: Decimal
    total_out: Decimal
    balance: Decimal


class CashbookSummaryResponse(ApiModel):
    group_id: uuid.UUID
    currency: str
    total_in: Decimal
    total_out: Decimal
    net_balance: Decimal
    entry_count: int
    by_method: list[MethodBalanceResponse]


class ChainVerificationResponse(ApiModel):
    group_id: uuid.UUID
    valid: bool
    entry_count: int
    last_hash: str

"""Pydantic schemas for Expenses & Reconciliations B10b (D03 B10, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from app.core.money import Money, PositiveMoney
from app.core.schemas import ApiModel
from app.modules.ledger.schemas import PaymentMethod

ExpenseStatus = Literal["pending", "posted", "rejected", "cancelled"]
ReconciliationStatus = Literal["open", "matched", "resolved_adjusted", "resolved_accepted"]


class ExpenseCreateRequest(ApiModel):
    title: str = Field(min_length=2, max_length=120)
    category: str | None = Field(default=None, max_length=80)
    amount: PositiveMoney
    incurred_on: date
    payee: str | None = Field(default=None, max_length=120)
    method: PaymentMethod
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)


class ExpenseResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    title: str
    category: str | None = None
    amount: Money
    incurred_on: date
    payee: str | None = None
    method: str
    status: ExpenseStatus
    requested_by: uuid.UUID
    decided_by: uuid.UUID | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None
    ledger_entry_id: uuid.UUID | None = None
    approval_request_id: uuid.UUID | None = None
    created_at: datetime
    document_ids: list[uuid.UUID] = Field(default_factory=list)


class ReconciliationLineInput(ApiModel):
    method: PaymentMethod
    counted_amount: Decimal = Field(ge=Decimal("0.00"))


class ReconciliationCreateRequest(ApiModel):
    as_of: date | None = None
    round_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=500)
    lines: list[ReconciliationLineInput] = Field(min_length=1, max_length=3)


class ReconciliationResolveRequest(ApiModel):
    resolution: Literal["adjustment", "accept"]
    method: PaymentMethod | None = None
    note: str | None = Field(default=None, min_length=3, max_length=500)


class ReconciliationLineResponse(ApiModel):
    method: PaymentMethod
    ledger_amount: Money
    counted_amount: Money


class ReconciliationResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    as_of: date
    round_id: uuid.UUID | None = None
    ledger_balance: Money
    counted_total: Money
    difference: Money
    status: ReconciliationStatus
    note: str | None = None
    created_by: uuid.UUID
    resolved_by: uuid.UUID | None = None
    resolved_at: datetime | None = None
    resolution_entry_id: uuid.UUID | None = None
    approval_request_id: uuid.UUID | None = None
    created_at: datetime
    lines: list[ReconciliationLineResponse] = Field(default_factory=list)

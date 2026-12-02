"""Pydantic schemas for Group Closure & Settlement B21 (D03 B21)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pydantic import Field

from app.core.money import Money
from app.core.schemas import ApiModel


class ClosureCheckItem(ApiModel):
    key: str
    passed: bool
    required: bool
    note_allowed: bool = False
    detail: str


class ClosureCheckResponse(ApiModel):
    group_id: uuid.UUID
    status: str
    can_close: bool
    can_close_with_notes: bool
    ledger_balance: Money = Decimal("0.00")
    outstanding_arrears_count: int = 0
    outstanding_arrears_amount: Money = Decimal("0.00")
    checks: list[ClosureCheckItem]
    failing_checks: list[str]


class GroupCloseRequest(ApiModel):
    acknowledgment_note: str | None = Field(default=None, max_length=1000)
    residual_balance_note: str | None = Field(default=None, max_length=1000)

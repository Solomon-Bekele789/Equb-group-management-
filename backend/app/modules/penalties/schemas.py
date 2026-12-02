"""Pydantic schemas for Penalties module B08 (D03 B08, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.money import Money
from app.core.schemas import ApiModel

PenaltyType = Literal["fixed", "percentage"]
PenaltyStatus = Literal["applied", "waived"]


class PenaltyResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    obligation_id: uuid.UUID
    period_key: str
    type: PenaltyType
    rule_value: Money
    amount: Money
    reason: str | None = None
    status: PenaltyStatus
    applied_at: datetime
    waived_by: uuid.UUID | None = None
    waived_at: datetime | None = None
    waived_reason: str | None = None
    approval_request_id: uuid.UUID | None = None


class PenaltyWaiveRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=500)


class PenaltyRunResponse(ApiModel):
    applied_count: int
    penalty_ids: list[uuid.UUID] = Field(default_factory=list)

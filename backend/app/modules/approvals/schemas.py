"""Pydantic schemas for Approvals module B11 (D03 B11, D06 §6)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.core.schemas import ApiModel

ApprovalAction = Literal[
    "payout_approve",
    "ledger_adjustment",
    "expense_post",
    "penalty_waive",
    "payment_reverse",
    "rule_change_apply",
    "member_remove",
    "round_close_override",
    "reconciliation_accept",
    "group_close",
]

ApprovalStatus = Literal["pending", "approved", "rejected", "expired", "cancelled"]
ApprovalDecisionValue = Literal["approve", "reject"]


class ApprovalDecideRequest(ApiModel):
    decision: ApprovalDecisionValue
    comment: str | None = Field(default=None, max_length=500)


class ApprovalDecisionResponse(ApiModel):
    request_id: uuid.UUID
    decider_user_id: uuid.UUID
    decision: ApprovalDecisionValue
    comment: str | None = None
    decided_at: datetime


class ApprovalRequestResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    action: str
    subject_type: str
    subject_id: uuid.UUID
    payload: dict[str, Any]
    payload_hash: str
    requested_by: uuid.UUID
    status: ApprovalStatus
    required_count: int
    approve_count: int
    reject_count: int
    reason: str | None = None
    expires_at: datetime
    executed_at: datetime | None = None
    result: dict[str, Any] | None = None
    created_at: datetime
    decisions: list[ApprovalDecisionResponse] = Field(default_factory=list)

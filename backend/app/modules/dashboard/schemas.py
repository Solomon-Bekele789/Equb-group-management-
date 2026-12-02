"""Pydantic schemas for Dashboard module B18 (D03 B18)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.money import Money


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class NextPayoutInfo(ApiModel):
    round_no: int
    recipient_membership_id: uuid.UUID | None = None
    recipient_display_name: str | None = None
    recipient_member_no: int | None = None
    payout_date: date
    expected_amount: Money
    status: str | None = None


class NextDeadlineItem(ApiModel):
    round_no: int
    due_on: date
    grace_ends_on: date
    status: str


class RecentReceiptItem(ApiModel):
    receipt_id: uuid.UUID
    payment_id: uuid.UUID
    receipt_no: str
    amount: Money
    issued_at: datetime


class RecentActivityItem(ApiModel):
    id: int
    action: str
    entity_type: str
    actor_role: str | None = None
    created_at: datetime


class OfficerDashboardResponse(ApiModel):
    role: str
    total_members: int
    active_members: int
    current_round_no: int | None = None
    current_round_status: str | None = None
    expected_amount_current_round: Money = Decimal("0.00")
    collected_amount_current_round: Money = Decimal("0.00")
    total_collected: Money = Decimal("0.00")
    total_paid_out: Money = Decimal("0.00")
    ledger_balance: Money = Decimal("0.00")
    next_three_deadlines: list[NextDeadlineItem] = []
    outstanding_count: int = 0
    outstanding_amount: Money = Decimal("0.00")
    pending_approvals_count: int = 0
    next_payout: NextPayoutInfo | None = None
    recent_activity: list[RecentActivityItem] = []


class MemberDashboardResponse(ApiModel):
    role: str
    own_next_due_date: date | None = None
    own_next_due_amount: Money | None = None
    own_outstanding_amount: Money = Decimal("0.00")
    own_payout_position: int | None = None
    own_payout_round_no: int | None = None
    own_payout_date: date | None = None
    next_payout: NextPayoutInfo | None = None
    recent_receipts: list[RecentReceiptItem] = []


class UserOverviewGroupItem(ApiModel):
    group_id: uuid.UUID
    group_name: str
    group_no: str
    role: str
    status: str
    currency: str
    next_due_date: date | None = None
    next_due_amount: Money | None = None
    outstanding_amount: Money = Decimal("0.00")
    unread_count: int = 0


class UserOverviewResponse(ApiModel):
    groups: list[UserOverviewGroupItem]

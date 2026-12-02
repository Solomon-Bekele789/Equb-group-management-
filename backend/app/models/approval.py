"""Approval policy, request, and decision ORM models (D06 §4, §6, B11)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_APPROVAL_ACTIONS = (
    "'payout_approve', 'ledger_adjustment', 'expense_post', 'penalty_waive', "
    "'payment_reverse', 'rule_change_apply', 'member_remove', "
    "'round_close_override', 'reconciliation_accept', 'group_close'"
)
_APPROVAL_STATUSES = "'pending', 'approved', 'rejected', 'expired', 'cancelled'"


class ApprovalPolicy(Base):
    __tablename__ = "approval_policies"

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equb_groups.id", ondelete="CASCADE"), primary_key=True
    )
    action: Mapped[str] = mapped_column(Text, primary_key=True)
    required_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    approver_roles: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)

    __table_args__ = (
        CheckConstraint(f"action IN ({_APPROVAL_ACTIONS})", name="ck_approval_policies_action"),
        CheckConstraint("required_count BETWEEN 1 AND 5", name="ck_approval_policies_count"),
    )


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equb_groups.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    subject_type: Mapped[str] = mapped_column(Text, nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    payload_hash: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="pending", server_default=text("'pending'")
    )
    required_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_approval_requests_group_status", "group_id", "status"),
        Index("ix_approval_requests_subject", "subject_type", "subject_id"),
        CheckConstraint(f"action IN ({_APPROVAL_ACTIONS})", name="ck_approval_requests_action"),
        CheckConstraint(f"status IN ({_APPROVAL_STATUSES})", name="ck_approval_requests_status"),
        CheckConstraint("required_count BETWEEN 1 AND 5", name="ck_approval_requests_count"),
    )


class ApprovalDecision(Base):
    __tablename__ = "approval_decisions"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("approval_requests.id", ondelete="CASCADE"),
        primary_key=True,
    )
    decider_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True
    )
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint("decision IN ('approve', 'reject')", name="ck_approval_decisions_decision"),
    )

"""Approval policy model (D06 §4)."""

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_APPROVAL_ACTIONS = (
    "'payout_approve', 'ledger_adjustment', 'expense_post', 'penalty_waive', "
    "'payment_reverse', 'rule_change_apply', 'member_remove', "
    "'round_close_override', 'reconciliation_accept', 'group_close'"
)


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

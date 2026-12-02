"""Group-related ORM models (D06 §4)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.membership import Membership


class GroupCounter(Base):
    """Single-row table locked during group creation to generate group_no."""

    __tablename__ = "group_counters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, server_default=text("1"))
    last_group_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class Group(Base):
    __tablename__ = "equb_groups"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    group_no: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'ETB'"))
    timezone: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'Africa/Addis_Ababa'")
    )
    contribution_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    frequency: Mapped[str] = mapped_column(Text, nullable=False)
    interval_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    schedule_calendar: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'gregorian'")
    )
    rounds_total: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_offset_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    grace_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    payout_method: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    settings: Mapped[GroupSettings] = relationship(
        back_populates="group", uselist=False, cascade="all, delete-orphan"
    )
    memberships: Mapped[list[Membership]] = relationship(back_populates="group")

    __table_args__ = (
        CheckConstraint("contribution_amount > 0", name="ck_groups_contribution_amount"),
        CheckConstraint(
            "status IN ('draft', 'active', 'suspended', 'completed', 'archived')",
            name="ck_groups_status",
        ),
        CheckConstraint(
            "frequency IN ('weekly', 'biweekly', 'monthly', 'custom_days')",
            name="ck_groups_frequency",
        ),
        CheckConstraint(
            "schedule_calendar IN ('gregorian', 'ethiopian')",
            name="ck_groups_schedule_calendar",
        ),
        CheckConstraint(
            "payout_method IN ('fixed_rotation', 'random_draw')",
            name="ck_groups_payout_method",
        ),
        CheckConstraint("rounds_total BETWEEN 2 AND 500", name="ck_groups_rounds_total"),
        CheckConstraint("due_offset_days BETWEEN 0 AND 30", name="ck_groups_due_offset_days"),
        CheckConstraint("grace_days BETWEEN 0 AND 14", name="ck_groups_grace_days"),
        CheckConstraint("length(name) BETWEEN 3 AND 80", name="ck_groups_name_length"),
        CheckConstraint(
            "(frequency = 'custom_days' AND interval_days BETWEEN 1 AND 365) "
            "OR (frequency <> 'custom_days' AND interval_days IS NULL)",
            name="ck_groups_interval_days",
        ),
    )


class GroupSettings(Base):
    __tablename__ = "group_settings"

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equb_groups.id", ondelete="CASCADE"), primary_key=True
    )
    penalty_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    penalty_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    penalty_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    penalty_cap: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    penalty_recurring: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    allow_partial_payments: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    payout_requires_full_collection: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    payout_deduction_type: Mapped[str] = mapped_column(
        Text, nullable=False, default="none", server_default=text("'none'")
    )
    payout_deduction_value: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00"), server_default=text("0")
    )
    require_reconciliation_on_close: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    reminder_days: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, default=lambda: [3, 1, 0], server_default=text("'{3,1,0}'")
    )
    voting_required_for_rule_changes: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    quorum_percent: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default=text("50")
    )
    approval_threshold_percent: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default=text("50")
    )
    allow_member_join_requests: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    sms_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    group: Mapped[Group] = relationship(back_populates="settings")

    __table_args__ = (
        CheckConstraint("quorum_percent BETWEEN 1 AND 100", name="ck_group_settings_quorum"),
        CheckConstraint(
            "approval_threshold_percent BETWEEN 1 AND 100",
            name="ck_group_settings_threshold",
        ),
        CheckConstraint(
            "payout_deduction_type IN ('none', 'fixed', 'percentage')",
            name="ck_group_settings_deduction_type",
        ),
    )


class GroupSettingsHistory(Base):
    __tablename__ = "group_settings_history"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equb_groups.id"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    rule_change_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("group_id", "version", name="uq_group_settings_history_version"),
    )

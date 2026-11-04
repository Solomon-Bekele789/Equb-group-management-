"""Ledger and counter ORM models (D06 §5)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

if TYPE_CHECKING:
    pass


class LedgerCounter(Base):
    """One row per group; locked on every ledger insert (D06 §5)."""

    __tablename__ = "ledger_counters"

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equb_groups.id", ondelete="CASCADE"), primary_key=True
    )
    last_entry_no: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    last_hash: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class LedgerEntry(Base):
    """Immutable cashbook record (D06 §5, D03 B10)."""

    __tablename__ = "ledger_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("equb_groups.id"), nullable=False
    )
    entry_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    method: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    # optional foreign keys
    round_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contribution_rounds.id"), nullable=True
    )
    membership_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("memberships.id"), nullable=True
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,  # FK to payments added after that table exists
    )
    payout_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    expense_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    penalty_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reverses_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ledger_entries.id"), nullable=True
    )
    reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    memo: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
    )
    prev_hash: Mapped[str] = mapped_column(Text, nullable=False)
    entry_hash: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        UniqueConstraint("group_id", "entry_no", name="uq_ledger_entries_group_entry_no"),
        UniqueConstraint("reverses_entry_id", name="uq_ledger_entries_reverses"),
        CheckConstraint(
            "type IN ('opening_balance','contribution','penalty','payout','fee',"
            "'expense','adjustment','reversal')",
            name="ck_ledger_entries_type",
        ),
        CheckConstraint(
            "direction IN ('in','out')",
            name="ck_ledger_entries_direction",
        ),
        CheckConstraint("amount > 0", name="ck_ledger_entries_amount_positive"),
        Index("ix_ledger_entries_group_occurred", "group_id", "occurred_on"),
        Index("ix_ledger_entries_group_type_occurred", "group_id", "type", "occurred_on"),
        Index("ix_ledger_entries_group_round", "group_id", "round_id"),
        Index("ix_ledger_entries_payment", "payment_id"),
        Index("ix_ledger_entries_payout", "payout_id"),
    )

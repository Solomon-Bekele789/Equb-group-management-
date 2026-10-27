"""LedgerService: B10a — ledger writes and opening balance (D03 B10, D06 §5).

Rules:
- ``LedgerService.post(...)`` is the ONLY writer of ``ledger_entries``.
- Every call locks the ``ledger_counters`` row (SELECT FOR UPDATE), assigns
  ``entry_no = last_entry_no + 1``, computes SHA-256 hash chain, and inserts.
- Opening balance may be posted only once per group, before any other entry.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, MemberContext
from app.core.errors import AppError, ErrorCode
from app.models.group import Group
from app.models.ledger import LedgerCounter, LedgerEntry
from app.modules.ledger.schemas import (
    CashbookResponse,
    LedgerEntryResponse,
    OpeningBalanceRequest,
)


@dataclass
class PostLedgerParams:
    """Parameters for a single ledger posting."""

    group_id: uuid.UUID
    entry_type: str  # ledger_type enum value
    direction: str   # 'in' | 'out'
    amount: Decimal
    method: str
    occurred_on: date
    created_by: uuid.UUID
    round_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    payment_id: uuid.UUID | None = None
    payout_id: uuid.UUID | None = None
    expense_id: uuid.UUID | None = None
    penalty_id: uuid.UUID | None = None
    reverses_entry_id: uuid.UUID | None = None
    reference: str | None = None
    memo: str | None = None


def _canonical_json(fields: dict) -> str:
    """Deterministic JSON for hashing (sorted keys, no extra whitespace)."""
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), default=str)


def _compute_hash(prev_hash: str, entry_fields: dict) -> str:
    """SHA-256 of prev_hash + canonical JSON of entry fields."""
    data = prev_hash + _canonical_json(entry_fields)
    return hashlib.sha256(data.encode()).hexdigest()


class LedgerService:
    def __init__(self, session: AsyncSession, audit: AuditService | None = None) -> None:
        self.session = session
        self.audit = audit

    # ──────────────────────────────────────────────────────────────────
    # Core writer
    # ──────────────────────────────────────────────────────────────────

    async def post(self, params: PostLedgerParams) -> LedgerEntry:
        """Post a single ledger entry atomically under the group row-lock.

        Must be called inside an existing transaction (the router's
        ``DbSession`` dependency handles that).
        """
        # Lock the counter row
        counter_res = await self.session.execute(
            select(LedgerCounter)
            .where(LedgerCounter.group_id == params.group_id)
            .with_for_update()
        )
        counter = counter_res.scalar_one_or_none()
        if counter is None:
            # Create on first use (group newly activated without a counter row)
            counter = LedgerCounter(group_id=params.group_id, last_entry_no=0, last_hash="")
            self.session.add(counter)
            await self.session.flush()
            # Re-lock after insert
            counter_res = await self.session.execute(
                select(LedgerCounter)
                .where(LedgerCounter.group_id == params.group_id)
                .with_for_update()
            )
            counter = counter_res.scalar_one()

        next_no = counter.last_entry_no + 1

        # Build the canonical fields for hashing (deterministic set)
        entry_fields = {
            "group_id": str(params.group_id),
            "entry_no": next_no,
            "type": params.entry_type,
            "direction": params.direction,
            "amount": str(params.amount),
            "method": params.method,
            "occurred_on": str(params.occurred_on),
            "round_id": str(params.round_id) if params.round_id else None,
            "membership_id": str(params.membership_id) if params.membership_id else None,
            "payment_id": str(params.payment_id) if params.payment_id else None,
            "reference": params.reference,
        }
        entry_hash = _compute_hash(counter.last_hash, entry_fields)

        entry = LedgerEntry(
            group_id=params.group_id,
            entry_no=next_no,
            type=params.entry_type,
            direction=params.direction,
            amount=params.amount,
            method=params.method,
            occurred_on=params.occurred_on,
            round_id=params.round_id,
            membership_id=params.membership_id,
            payment_id=params.payment_id,
            payout_id=params.payout_id,
            expense_id=params.expense_id,
            penalty_id=params.penalty_id,
            reverses_entry_id=params.reverses_entry_id,
            reference=params.reference,
            memo=params.memo,
            created_by=params.created_by,
            prev_hash=counter.last_hash,
            entry_hash=entry_hash,
        )
        self.session.add(entry)

        # Update the counter (cannot UPDATE the immutable entries table, counter is mutable)
        counter.last_entry_no = next_no
        counter.last_hash = entry_hash
        await self.session.flush()

        return entry

    # ──────────────────────────────────────────────────────────────────
    # Opening balance (D03 B10a)
    # ──────────────────────────────────────────────────────────────────

    async def post_opening_balance(
        self,
        group_id: uuid.UUID,
        req: OpeningBalanceRequest,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> LedgerEntryResponse:
        """Owner may post one opening balance before any other entry."""
        from app.core.auth import check_roles

        check_roles(ctx, {"owner"})

        # Check no existing entries
        existing = await self.session.execute(
            select(func.count()).select_from(LedgerEntry).where(LedgerEntry.group_id == group_id)
        )
        if existing.scalar_one() > 0:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Opening balance can only be posted before any other ledger entry.",
            )

        # Ensure group exists and is active
        from app.models.group import Group

        grp_res = await self.session.execute(select(Group).where(Group.id == group_id))
        grp = grp_res.scalar_one_or_none()
        if grp is None or grp.status != "active":
            raise AppError(ErrorCode.GROUP_NOT_ACTIVE)

        entry = await self.post(
            PostLedgerParams(
                group_id=group_id,
                entry_type="opening_balance",
                direction="in",
                amount=req.amount,
                method=req.method,
                occurred_on=req.occurred_on,
                created_by=user.user_id,
                memo=req.memo,
            )
        )

        if self.audit:
            await self.audit.record(
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="ledger.opening_balance",
                entity_type="ledger_entry",
                entity_id=entry.id,
                after={"entry_no": entry.entry_no, "amount": str(req.amount), "method": req.method},
            )

        return LedgerEntryResponse.model_validate(entry)

    # ──────────────────────────────────────────────────────────────────
    # Read helpers
    # ──────────────────────────────────────────────────────────────────

    async def list_entries(
        self,
        group_id: uuid.UUID,
        *,
        entry_type: str | None = None,
        method: str | None = None,
        round_id: uuid.UUID | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        limit: int = 50,
        cursor: uuid.UUID | None = None,
    ) -> list[LedgerEntry]:
        q = select(LedgerEntry).where(LedgerEntry.group_id == group_id)
        if entry_type:
            q = q.where(LedgerEntry.type == entry_type)
        if method:
            q = q.where(LedgerEntry.method == method)
        if round_id:
            q = q.where(LedgerEntry.round_id == round_id)
        if from_date:
            q = q.where(LedgerEntry.occurred_on >= from_date)
        if to_date:
            q = q.where(LedgerEntry.occurred_on <= to_date)
        if cursor:
            # Keyset: entries after the cursor id (by entry_no desc)
            sub = select(LedgerEntry.entry_no).where(LedgerEntry.id == cursor).scalar_subquery()
            q = q.where(LedgerEntry.entry_no < sub)
        q = q.order_by(LedgerEntry.entry_no.desc()).limit(limit)
        res = await self.session.execute(q)
        return list(res.scalars().all())

    async def get_entry(self, entry_id: uuid.UUID) -> LedgerEntry:
        res = await self.session.execute(
            select(LedgerEntry).where(LedgerEntry.id == entry_id)
        )
        entry = res.scalar_one_or_none()
        if entry is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Ledger entry not found.")
        return entry

    async def get_cashbook(
        self,
        group_id: uuid.UUID,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> CashbookResponse:
        """Opening/in/out/closing balance by direction (D03 B10)."""
        q = select(LedgerEntry).where(LedgerEntry.group_id == group_id)
        if from_date:
            q = q.where(LedgerEntry.occurred_on >= from_date)
        if to_date:
            q = q.where(LedgerEntry.occurred_on <= to_date)
        res = await self.session.execute(q)
        entries = list(res.scalars().all())

        total_in = sum(e.amount for e in entries if e.direction == "in")
        total_out = sum(e.amount for e in entries if e.direction == "out")
        balance = total_in - total_out

        # Opening balance is the sum of all 'in' entries before from_date
        opening_balance = Decimal("0.00")
        if from_date:
            ob_res = await self.session.execute(
                select(func.coalesce(func.sum(LedgerEntry.amount), Decimal("0")))
                .where(LedgerEntry.group_id == group_id)
                .where(LedgerEntry.direction == "in")
                .where(LedgerEntry.occurred_on < from_date)
            )
            out_before_res = await self.session.execute(
                select(func.coalesce(func.sum(LedgerEntry.amount), Decimal("0")))
                .where(LedgerEntry.group_id == group_id)
                .where(LedgerEntry.direction == "out")
                .where(LedgerEntry.occurred_on < from_date)
            )
            opening_balance = (ob_res.scalar_one() or Decimal("0")) - (
                out_before_res.scalar_one() or Decimal("0")
            )

        return CashbookResponse(
            opening_balance=opening_balance,
            total_in=total_in,
            total_out=total_out,
            closing_balance=opening_balance + total_in - total_out,
        )

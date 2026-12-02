"""Append-only hash-chained ledger service B10a (D03 B10, D06 §5)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, require_role
from app.core.clock import Clock, today_in
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, format_money, quantize_money
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.group import Group
from app.models.ledger import LedgerCounter, LedgerEntry
from app.modules.ledger.schemas import (
    CashbookSummaryResponse,
    ChainVerificationResponse,
    LedgerEntryResponse,
    MethodBalanceResponse,
    OpeningBalanceRequest,
    PaymentMethod,
)

_LEDGER_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}
_METHODS: tuple[PaymentMethod, ...] = ("cash", "bank_transfer", "mobile_money")


def compute_entry_hash(
    *,
    group_id: uuid.UUID,
    entry_no: int,
    entry_type: str,
    direction: str,
    amount: Decimal,
    method: str,
    occurred_on: date,
    round_id: uuid.UUID | None,
    membership_id: uuid.UUID | None,
    payment_id: uuid.UUID | None,
    payout_id: uuid.UUID | None,
    expense_id: uuid.UUID | None,
    penalty_id: uuid.UUID | None,
    reverses_entry_id: uuid.UUID | None,
    reference: str | None,
    memo: str | None,
    created_by: uuid.UUID,
    prev_hash: str,
) -> str:
    """Compute canonical SHA-256 hash linking an entry to ``prev_hash``."""
    parts = [
        str(group_id),
        str(entry_no),
        entry_type,
        direction,
        format_money(amount),
        method,
        occurred_on.isoformat(),
        str(round_id) if round_id else "",
        str(membership_id) if membership_id else "",
        str(payment_id) if payment_id else "",
        str(payout_id) if payout_id else "",
        str(expense_id) if expense_id else "",
        str(penalty_id) if penalty_id else "",
        str(reverses_entry_id) if reverses_entry_id else "",
        reference or "",
        memo or "",
        str(created_by),
        prev_hash,
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _to_response(entry: LedgerEntry) -> LedgerEntryResponse:
    return LedgerEntryResponse(
        id=entry.id,
        group_id=entry.group_id,
        entry_no=entry.entry_no,
        type=entry.type,
        direction=entry.direction,
        amount=entry.amount,
        method=entry.method,
        occurred_on=entry.occurred_on,
        round_id=entry.round_id,
        membership_id=entry.membership_id,
        payment_id=entry.payment_id,
        payout_id=entry.payout_id,
        expense_id=entry.expense_id,
        penalty_id=entry.penalty_id,
        reverses_entry_id=entry.reverses_entry_id,
        reference=entry.reference,
        memo=entry.memo,
        created_by=entry.created_by,
        created_at=entry.created_at,
        prev_hash=entry.prev_hash,
        entry_hash=entry.entry_hash,
    )


class LedgerService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.audit = audit

    async def _lock_counter(self, group_id: uuid.UUID) -> LedgerCounter:
        stmt = (
            pg_insert(LedgerCounter)
            .values(group_id=group_id, last_entry_no=0, last_hash="")
            .on_conflict_do_nothing(index_elements=[LedgerCounter.group_id])
        )
        await self.session.execute(stmt)
        counter = (
            await self.session.execute(
                select(LedgerCounter).where(LedgerCounter.group_id == group_id).with_for_update()
            )
        ).scalar_one()
        return counter

    async def method_balance(self, group_id: uuid.UUID, method: str) -> Decimal:
        signed_amount = case(
            (LedgerEntry.direction == "in", LedgerEntry.amount),
            else_=-LedgerEntry.amount,
        )
        bal = (
            await self.session.execute(
                select(func.coalesce(func.sum(signed_amount), ZERO)).where(
                    LedgerEntry.group_id == group_id,
                    LedgerEntry.method == method,
                )
            )
        ).scalar_one()
        return quantize_money(Decimal(str(bal)))

    async def post(
        self,
        *,
        group_id: uuid.UUID,
        entry_type: str,
        direction: str,
        amount: Decimal,
        method: str,
        occurred_on: date,
        created_by: uuid.UUID,
        actor_role: str | None = None,
        round_id: uuid.UUID | None = None,
        membership_id: uuid.UUID | None = None,
        payment_id: uuid.UUID | None = None,
        payout_id: uuid.UUID | None = None,
        expense_id: uuid.UUID | None = None,
        penalty_id: uuid.UUID | None = None,
        reverses_entry_id: uuid.UUID | None = None,
        reference: str | None = None,
        memo: str | None = None,
    ) -> LedgerEntry:
        """Append one immutable hash-chained entry after locking ``ledger_counters``."""
        clean_amount = quantize_money(amount)
        if clean_amount <= ZERO:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Ledger amount must be greater than zero.",
            )

        counter = await self._lock_counter(group_id)
        if direction == "out":
            available = await self.method_balance(group_id, method)
            if available < clean_amount:
                raise AppError(
                    ErrorCode.INSUFFICIENT_FUNDS,
                    message=(
                        f"Insufficient {method} balance: available {format_money(available)}, "
                        f"required {format_money(clean_amount)}."
                    ),
                )

        next_no = counter.last_entry_no + 1
        prev_hash = counter.last_hash
        entry_hash = compute_entry_hash(
            group_id=group_id,
            entry_no=next_no,
            entry_type=entry_type,
            direction=direction,
            amount=clean_amount,
            method=method,
            occurred_on=occurred_on,
            round_id=round_id,
            membership_id=membership_id,
            payment_id=payment_id,
            payout_id=payout_id,
            expense_id=expense_id,
            penalty_id=penalty_id,
            reverses_entry_id=reverses_entry_id,
            reference=reference,
            memo=memo,
            created_by=created_by,
            prev_hash=prev_hash,
        )
        now: datetime = self.clock.now()
        entry = LedgerEntry(
            id=uuid.uuid4(),
            group_id=group_id,
            entry_no=next_no,
            type=entry_type,
            direction=direction,
            amount=clean_amount,
            method=method,
            occurred_on=occurred_on,
            round_id=round_id,
            membership_id=membership_id,
            payment_id=payment_id,
            payout_id=payout_id,
            expense_id=expense_id,
            penalty_id=penalty_id,
            reverses_entry_id=reverses_entry_id,
            reference=reference,
            memo=memo,
            created_by=created_by,
            created_at=now,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )
        self.session.add(entry)
        counter.last_entry_no = next_no
        counter.last_hash = entry_hash
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="ledger.entry_posted",
                entity_type="ledger_entry",
                entity_id=entry.id,
                group_id=group_id,
                actor_user_id=created_by,
                actor_role=actor_role,
                after={
                    "entry_no": next_no,
                    "type": entry_type,
                    "direction": direction,
                    "amount": format_money(clean_amount),
                    "method": method,
                },
            )
        return entry

    async def post_opening_balance(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        req: OpeningBalanceRequest,
    ) -> LedgerEntryResponse:
        ctx = await require_role(group_id, {"owner"}, user, self.session, active_only=True)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        non_opening = (
            await self.session.execute(
                select(LedgerEntry.id).where(
                    LedgerEntry.group_id == group_id,
                    LedgerEntry.type != "opening_balance",
                )
            )
        ).first()
        if non_opening is not None:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Opening balance can only be recorded before financial transactions exist.",
            )

        duplicate_method = (
            await self.session.execute(
                select(LedgerEntry.id).where(
                    LedgerEntry.group_id == group_id,
                    LedgerEntry.type == "opening_balance",
                    LedgerEntry.method == req.method,
                )
            )
        ).first()
        if duplicate_method is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                message=f"Opening balance already recorded for method '{req.method}'.",
            )

        occurred = req.occurred_on or today_in(self.clock, group.timezone)
        entry = await self.post(
            group_id=group_id,
            entry_type="opening_balance",
            direction="in",
            amount=req.amount,
            method=req.method,
            occurred_on=occurred,
            created_by=user.user_id,
            actor_role=ctx.role,
            reference=req.reference,
            memo=req.memo,
        )
        return _to_response(entry)

    async def list_entries(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        entry_type: str | None = None,
        direction: str | None = None,
        method: str | None = None,
        round_id: uuid.UUID | None = None,
        membership_id: uuid.UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> Page[LedgerEntryResponse]:
        await require_role(group_id, _LEDGER_READ_ROLES, user, self.session)

        stmt = select(LedgerEntry).where(LedgerEntry.group_id == group_id)
        if entry_type is not None:
            stmt = stmt.where(LedgerEntry.type == entry_type)
        if direction is not None:
            stmt = stmt.where(LedgerEntry.direction == direction)
        if method is not None:
            stmt = stmt.where(LedgerEntry.method == method)
        if round_id is not None:
            stmt = stmt.where(LedgerEntry.round_id == round_id)
        if membership_id is not None:
            stmt = stmt.where(LedgerEntry.membership_id == membership_id)
        if date_from is not None:
            stmt = stmt.where(LedgerEntry.occurred_on >= date_from)
        if date_to is not None:
            stmt = stmt.where(LedgerEntry.occurred_on <= date_to)

        if page.cursor:
            (last_entry_no_str,) = decode_cursor(page.cursor, expected_length=1)
            stmt = stmt.where(LedgerEntry.entry_no < int(str(last_entry_no_str)))

        stmt = stmt.order_by(LedgerEntry.entry_no.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        return build_page([_to_response(e) for e in rows], page.limit, lambda e: (str(e.entry_no),))

    async def get_entry(self, entry_id: uuid.UUID, user: CurrentUser) -> LedgerEntryResponse:
        entry = (
            await self.session.execute(select(LedgerEntry).where(LedgerEntry.id == entry_id))
        ).scalar_one_or_none()
        if entry is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(entry.group_id, _LEDGER_READ_ROLES, user, self.session)
        return _to_response(entry)

    async def get_cashbook(self, group_id: uuid.UUID, user: CurrentUser) -> CashbookSummaryResponse:
        await require_role(group_id, _LEDGER_READ_ROLES, user, self.session)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        rows = (
            await self.session.execute(
                select(
                    LedgerEntry.method,
                    func.coalesce(
                        func.sum(
                            case((LedgerEntry.direction == "in", LedgerEntry.amount), else_=ZERO)
                        ),
                        ZERO,
                    ),
                    func.coalesce(
                        func.sum(
                            case((LedgerEntry.direction == "out", LedgerEntry.amount), else_=ZERO)
                        ),
                        ZERO,
                    ),
                    func.count(LedgerEntry.id),
                )
                .where(LedgerEntry.group_id == group_id)
                .group_by(LedgerEntry.method)
            )
        ).all()

        totals_by_method: dict[str, tuple[Decimal, Decimal]] = {}
        entry_count = 0
        for method, t_in, t_out, cnt in rows:
            totals_by_method[method] = (
                quantize_money(Decimal(str(t_in))),
                quantize_money(Decimal(str(t_out))),
            )
            entry_count += int(cnt)

        breakdown: list[MethodBalanceResponse] = []
        grand_in = ZERO
        grand_out = ZERO
        for method in _METHODS:
            m_in, m_out = totals_by_method.get(method, (ZERO, ZERO))
            grand_in = quantize_money(grand_in + m_in)
            grand_out = quantize_money(grand_out + m_out)
            breakdown.append(
                MethodBalanceResponse(
                    method=method,
                    total_in=m_in,
                    total_out=m_out,
                    balance=quantize_money(m_in - m_out),
                )
            )

        return CashbookSummaryResponse(
            group_id=group_id,
            currency=group.currency,
            total_in=grand_in,
            total_out=grand_out,
            net_balance=quantize_money(grand_in - grand_out),
            entry_count=entry_count,
            by_method=breakdown,
        )

    async def verify_chain(self, group_id: uuid.UUID) -> ChainVerificationResponse:
        entries = list(
            (
                await self.session.execute(
                    select(LedgerEntry)
                    .where(LedgerEntry.group_id == group_id)
                    .order_by(LedgerEntry.entry_no.asc())
                )
            )
            .scalars()
            .all()
        )
        expected_no = 1
        expected_prev = ""
        for e in entries:
            if e.entry_no != expected_no or e.prev_hash != expected_prev:
                return ChainVerificationResponse(
                    group_id=group_id,
                    valid=False,
                    entry_count=len(entries),
                    last_hash=expected_prev,
                )
            expected_hash = compute_entry_hash(
                group_id=e.group_id,
                entry_no=e.entry_no,
                entry_type=e.type,
                direction=e.direction,
                amount=e.amount,
                method=e.method,
                occurred_on=e.occurred_on,
                round_id=e.round_id,
                membership_id=e.membership_id,
                payment_id=e.payment_id,
                payout_id=e.payout_id,
                expense_id=e.expense_id,
                penalty_id=e.penalty_id,
                reverses_entry_id=e.reverses_entry_id,
                reference=e.reference,
                memo=e.memo,
                created_by=e.created_by,
                prev_hash=e.prev_hash,
            )
            if e.entry_hash != expected_hash:
                return ChainVerificationResponse(
                    group_id=group_id,
                    valid=False,
                    entry_count=len(entries),
                    last_hash=expected_prev,
                )
            expected_no += 1
            expected_prev = e.entry_hash
        return ChainVerificationResponse(
            group_id=group_id,
            valid=True,
            entry_count=len(entries),
            last_hash=expected_prev,
        )

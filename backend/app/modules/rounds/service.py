"""Service layer for Rounds and Obligations module B06 (D03 B06, D06 §2, §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import AuditService
from app.core.auth import CurrentUser
from app.core.clock import Clock, get_clock, today_in
from app.core.errors import AppError, ErrorCode
from app.core.money import derive_payment_state
from app.models.expense import Reconciliation
from app.models.group import Group, GroupSettings
from app.models.membership import Membership
from app.models.payout import Payout
from app.models.round import Obligation, Round
from app.modules.rounds.schemas import (
    ObligationResponse,
    ObligationStatus,
    PaymentState,
    RoundCloseRequest,
    RoundRecipient,
    RoundResponse,
    RoundScheduleItem,
    RoundStatus,
    RoundUpdateRequest,
)


class RoundService:
    def __init__(
        self,
        session: AsyncSession,
        audit: AuditService | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.session = session
        self.audit = audit
        self.clock = clock or get_clock()

    def _get_group_today(self, group: Group) -> date:
        return today_in(self.clock, group.timezone or "Africa/Addis_Ababa")

    async def _get_group(self, group_id: uuid.UUID) -> Group:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Group not found.")
        return group

    async def _get_round(self, round_id: uuid.UUID) -> Round:
        res = await self.session.execute(
            select(Round)
            .where(Round.id == round_id)
            .options(selectinload(Round.recipient), selectinload(Round.group))
        )
        round_item = res.scalar_one_or_none()
        if round_item is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Round not found.")
        return round_item

    async def _to_round_response(self, round_item: Round) -> RoundResponse:
        # Calculate obligation aggregates
        agg_res = await self.session.execute(
            select(
                func.count(Obligation.id),
                func.coalesce(
                    func.sum(Obligation.base_amount + Obligation.penalty_amount), Decimal("0.00")
                ),
                func.coalesce(func.sum(Obligation.verified_amount), Decimal("0.00")),
            ).where(Obligation.round_id == round_item.id)
        )
        count, total_expected, total_verified = agg_res.one()
        total_outstanding = max(Decimal("0.00"), total_expected - total_verified)

        recipient_dto = None
        if round_item.recipient:
            recipient_dto = RoundRecipient(
                membership_id=round_item.recipient.id,
                member_no=round_item.recipient.member_no,
                display_name=round_item.recipient.display_name,
            )

        return RoundResponse(
            id=round_item.id,
            group_id=round_item.group_id,
            round_no=round_item.round_no,
            status=cast(RoundStatus, round_item.status),
            opens_on=round_item.opens_on,
            due_on=round_item.due_on,
            grace_ends_on=round_item.grace_ends_on,
            recipient=recipient_dto,
            rules_snapshot=round_item.rules_snapshot,
            opened_at=round_item.opened_at,
            closed_at=round_item.closed_at,
            closed_by=round_item.closed_by,
            close_override=bool(round_item.close_override),
            version=round_item.version,
            obligations_count=count or 0,
            total_expected=total_expected or Decimal("0.00"),
            total_verified=total_verified or Decimal("0.00"),
            total_outstanding=total_outstanding,
        )

    def _to_obligation_response(
        self,
        ob: Obligation,
        m: Membership,
        round_no: int,
        today: date,
    ) -> ObligationResponse:
        state = derive_payment_state(
            status=ob.status,
            verified_amount=ob.verified_amount,
            base_amount=ob.base_amount,
            penalty_amount=ob.penalty_amount,
            due_on=ob.due_on,
            grace_ends_on=ob.grace_ends_on,
            today=today,
        )
        total_due = ob.base_amount + ob.penalty_amount
        outstanding = max(Decimal("0.00"), total_due - ob.verified_amount)

        return ObligationResponse(
            id=ob.id,
            group_id=ob.group_id,
            round_id=ob.round_id,
            round_no=round_no,
            membership_id=ob.membership_id,
            member_no=m.member_no,
            display_name=m.display_name,
            base_amount=ob.base_amount,
            penalty_amount=ob.penalty_amount,
            verified_amount=ob.verified_amount,
            outstanding_amount=outstanding,
            status=cast(ObligationStatus, ob.status),
            payment_state=cast(PaymentState, state),
            due_on=ob.due_on,
            grace_ends_on=ob.grace_ends_on,
            paid_at=ob.paid_at,
            version=ob.version,
        )

    # --- Scheduled Job: Open Due Rounds (D03 B06) ---

    async def open_due_rounds(
        self,
        group_id: uuid.UUID | None = None,
        as_of_date: date | None = None,
    ) -> list[RoundResponse]:
        """Scheduled job: opens scheduled rounds whose opens_on <= today in group time zone."""
        group_query = select(Group).where(Group.status == "active")
        if group_id is not None:
            group_query = group_query.where(Group.id == group_id)

        groups_res = await self.session.execute(group_query)
        groups = groups_res.scalars().all()

        opened_rounds: list[RoundResponse] = []
        now = self.clock.now()

        for group in groups:
            today = as_of_date or self._get_group_today(group)

            rounds_res = await self.session.execute(
                select(Round)
                .where(
                    Round.group_id == group.id,
                    Round.status == "scheduled",
                    Round.opens_on <= today,
                )
                .order_by(Round.round_no.asc())
            )
            scheduled_rounds = rounds_res.scalars().all()

            for rnd in scheduled_rounds:
                # Early check: previous round must be open or closed
                if rnd.round_no > 1:
                    prev_res = await self.session.execute(
                        select(Round).where(
                            Round.group_id == group.id,
                            Round.round_no == rnd.round_no - 1,
                        )
                    )
                    prev_round = prev_res.scalar_one_or_none()
                    if prev_round and prev_round.status == "scheduled":
                        # Cannot open next round while previous is still scheduled
                        break

                await self._do_open_round(rnd, group, now)
                opened_rounds.append(await self._to_round_response(rnd))

        if opened_rounds:
            await self.session.flush()

        return opened_rounds

    async def _do_open_round(self, rnd: Round, group: Group, now: datetime) -> None:
        """Core logic to snapshot rules and generate obligations for active/suspended members."""
        # 1. Rules snapshot
        settings_res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group.id)
        )
        settings = settings_res.scalar_one_or_none()

        rnd.rules_snapshot = {
            "contribution_amount": str(group.contribution_amount),
            "currency": group.currency,
            "frequency": group.frequency,
            "interval_days": group.interval_days,
            "due_offset_days": group.due_offset_days,
            "grace_days": group.grace_days,
            "payout_method": group.payout_method,
            "penalty_enabled": settings.penalty_enabled if settings else False,
            "penalty_type": settings.penalty_type if settings else None,
            "penalty_value": str(settings.penalty_value)
            if settings and settings.penalty_value
            else None,
            "penalty_cap": str(settings.penalty_cap) if settings and settings.penalty_cap else None,
            "penalty_recurring": settings.penalty_recurring if settings else False,
            "allow_partial_payments": settings.allow_partial_payments if settings else True,
            "payout_requires_full_collection": settings.payout_requires_full_collection
            if settings
            else True,
            "payout_deduction_type": settings.payout_deduction_type if settings else "none",
            "payout_deduction_value": str(settings.payout_deduction_value) if settings else "0.00",
            "require_reconciliation_on_close": settings.require_reconciliation_on_close
            if settings
            else True,
        }

        # 2. Obligations for active and suspended members
        members_res = await self.session.execute(
            select(Membership).where(
                Membership.group_id == group.id,
                Membership.status.in_(["active", "suspended"]),
            )
        )
        members = members_res.scalars().all()

        due_on = rnd.opens_on + timedelta(days=group.due_offset_days)
        grace_ends_on = due_on + timedelta(days=group.grace_days)

        # Update round due dates if not already aligned
        rnd.due_on = due_on
        rnd.grace_ends_on = grace_ends_on

        for m in members:
            # Check existing (idempotency)
            existing_ob = await self.session.execute(
                select(Obligation).where(
                    Obligation.round_id == rnd.id,
                    Obligation.membership_id == m.id,
                )
            )
            if existing_ob.scalar_one_or_none() is None:
                ob = Obligation(
                    id=uuid.uuid4(),
                    group_id=group.id,
                    round_id=rnd.id,
                    membership_id=m.id,
                    base_amount=group.contribution_amount,
                    penalty_amount=Decimal("0.00"),
                    verified_amount=Decimal("0.00"),
                    status="open",
                    due_on=due_on,
                    grace_ends_on=grace_ends_on,
                    version=1,
                    created_at=now,
                )
                self.session.add(ob)

        # 3. Mark round open
        rnd.status = "open"
        rnd.opened_at = now
        rnd.version += 1

        # 4. Audit
        if self.audit:
            await self.audit.log(
                group_id=group.id,
                actor_user_id=None,
                actor_role="system",
                action="round.opened",
                entity_type="round",
                entity_id=rnd.id,
                after={"round_no": rnd.round_no, "opens_on": str(rnd.opens_on)},
            )

    # --- Early Open Round (Officer action) ---

    async def open_round(self, round_id: uuid.UUID, user: CurrentUser) -> RoundResponse:
        rnd = await self._get_round(round_id)
        if rnd.status != "scheduled":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message=f"Cannot open round in status '{rnd.status}'.",
            )

        group = await self._get_group(rnd.group_id)
        if group.status != "active":
            raise AppError(
                ErrorCode.GROUP_NOT_ACTIVE,
                message="Cannot open rounds for a group that is not active.",
            )

        if rnd.round_no > 1:
            prev_res = await self.session.execute(
                select(Round).where(
                    Round.group_id == group.id,
                    Round.round_no == rnd.round_no - 1,
                )
            )
            prev_round = prev_res.scalar_one_or_none()
            if prev_round and prev_round.status == "scheduled":
                raise AppError(
                    ErrorCode.RULE_VIOLATION,
                    message="Previous round must be open or closed before opening this round.",
                )

        now = self.clock.now()
        await self._do_open_round(rnd, group, now)
        await self.session.flush()
        return await self._to_round_response(rnd)

    # --- Close Round (Officer action) ---

    async def close_round(
        self,
        round_id: uuid.UUID,
        user: CurrentUser,
        req: RoundCloseRequest,
    ) -> RoundResponse:
        rnd = await self._get_round(round_id)
        if rnd.status == "closed":
            raise AppError(ErrorCode.ROUND_CLOSED)
        if rnd.status != "open":
            raise AppError(ErrorCode.ROUND_NOT_OPEN)

        group = await self._get_group(rnd.group_id)
        today = self._get_group_today(group)

        # Check obligations payment state
        obs_res = await self.session.execute(
            select(Obligation).where(Obligation.round_id == rnd.id)
        )
        obligations = obs_res.scalars().all()

        unpaid_count = 0
        for ob in obligations:
            state = derive_payment_state(
                status=ob.status,
                verified_amount=ob.verified_amount,
                base_amount=ob.base_amount,
                penalty_amount=ob.penalty_amount,
                due_on=ob.due_on,
                grace_ends_on=ob.grace_ends_on,
                today=today,
            )
            if state in ("pending", "partial", "late", "overdue"):
                unpaid_count += 1

        if unpaid_count > 0 and not req.override:
            raise AppError(
                ErrorCode.APPROVAL_REQUIRED,
                message=(
                    f"Round has {unpaid_count} uncollected obligations. "
                    "Override flag/approval is required to close with arrears."
                ),
            )

        payout = (
            await self.session.execute(
                select(Payout).where(
                    Payout.round_id == rnd.id,
                    Payout.status != "cancelled",
                )
            )
        ).scalar_one_or_none()
        if payout is not None and payout.status in ("pending", "approved"):
            raise AppError(
                ErrorCode.CONFLICT,
                message="Complete or cancel the active round payout before closing.",
            )
        if (payout is None or payout.status != "completed") and not req.override:
            raise AppError(
                ErrorCode.APPROVAL_REQUIRED,
                message="Round payout must be completed before closing without override.",
            )

        rules = rnd.rules_snapshot or {}
        if bool(rules.get("require_reconciliation_on_close", False)) and not req.override:
            recs = list(
                (
                    await self.session.execute(
                        select(Reconciliation).where(
                            Reconciliation.group_id == rnd.group_id,
                            Reconciliation.round_id == rnd.id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            has_open = any(r.status == "open" for r in recs)
            has_resolved = any(
                r.status in ("matched", "resolved_adjusted", "resolved_accepted") for r in recs
            )
            if has_open or not has_resolved:
                raise AppError(
                    ErrorCode.RECONCILIATION_UNRESOLVED,
                    message="Resolve round cashbook reconciliation before closing this round.",
                )

        now = self.clock.now()
        rnd.status = "closed"
        rnd.closed_at = now
        rnd.closed_by = user.user_id
        rnd.close_override = req.override
        rnd.version += 1

        if self.audit:
            await self.audit.log(
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="officer",
                action="round.closed",
                entity_type="round",
                entity_id=rnd.id,
                after={
                    "round_no": rnd.round_no,
                    "close_override": req.override,
                    "override_reason": req.override_reason,
                },
            )

        await self.session.flush()
        return await self._to_round_response(rnd)

    # --- Query Rounds and Schedule ---

    async def list_rounds(self, group_id: uuid.UUID) -> list[RoundResponse]:
        await self._get_group(group_id)
        res = await self.session.execute(
            select(Round)
            .where(Round.group_id == group_id)
            .options(selectinload(Round.recipient))
            .order_by(Round.round_no.asc())
        )
        rounds = res.scalars().all()
        return [await self._to_round_response(r) for r in rounds]

    async def get_schedule(self, group_id: uuid.UUID) -> list[RoundScheduleItem]:
        await self._get_group(group_id)
        res = await self.session.execute(
            select(Round)
            .where(Round.group_id == group_id)
            .options(selectinload(Round.recipient))
            .order_by(Round.round_no.asc())
        )
        rounds = res.scalars().all()

        schedule = []
        for r in rounds:
            recipient_dto = None
            if r.recipient:
                recipient_dto = RoundRecipient(
                    membership_id=r.recipient.id,
                    member_no=r.recipient.member_no,
                    display_name=r.recipient.display_name,
                )
            schedule.append(
                RoundScheduleItem(
                    round_id=r.id,
                    round_no=r.round_no,
                    status=cast(RoundStatus, r.status),
                    opens_on=r.opens_on,
                    due_on=r.due_on,
                    grace_ends_on=r.grace_ends_on,
                    recipient=recipient_dto,
                )
            )
        return schedule

    async def get_round(self, round_id: uuid.UUID) -> RoundResponse:
        rnd = await self._get_round(round_id)
        return await self._to_round_response(rnd)

    async def update_round(
        self,
        round_id: uuid.UUID,
        user: CurrentUser,
        req: RoundUpdateRequest,
    ) -> RoundResponse:
        rnd = await self._get_round(round_id)
        if rnd.status != "scheduled":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Can only edit dates of a scheduled round.",
            )

        if req.opens_on:
            # Validate order against previous and next rounds
            if rnd.round_no > 1:
                prev_res = await self.session.execute(
                    select(Round).where(
                        Round.group_id == rnd.group_id,
                        Round.round_no == rnd.round_no - 1,
                    )
                )
                prev_rnd = prev_res.scalar_one_or_none()
                if prev_rnd and req.opens_on < prev_rnd.opens_on:
                    raise AppError(
                        ErrorCode.VALIDATION_ERROR,
                        message="opens_on cannot be earlier than previous round's opens_on.",
                    )

            next_res = await self.session.execute(
                select(Round).where(
                    Round.group_id == rnd.group_id,
                    Round.round_no == rnd.round_no + 1,
                )
            )
            next_rnd = next_res.scalar_one_or_none()
            if next_rnd and req.opens_on > next_rnd.opens_on:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="opens_on cannot be later than next round's opens_on.",
                )

            rnd.opens_on = req.opens_on

        if req.due_on:
            if req.due_on < rnd.opens_on:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="due_on cannot be earlier than opens_on.",
                )
            rnd.due_on = req.due_on

        if req.grace_ends_on:
            if req.grace_ends_on < rnd.due_on:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="grace_ends_on cannot be earlier than due_on.",
                )
            rnd.grace_ends_on = req.grace_ends_on

        rnd.version += 1
        if self.audit:
            await self.audit.log(
                group_id=rnd.group_id,
                actor_user_id=user.user_id,
                actor_role="officer",
                action="round.updated",
                entity_type="round",
                entity_id=rnd.id,
                after={
                    "opens_on": str(rnd.opens_on),
                    "due_on": str(rnd.due_on),
                    "grace_ends_on": str(rnd.grace_ends_on),
                },
            )
        await self.session.flush()
        return await self._to_round_response(rnd)

    # --- Query Obligations ---

    async def list_obligations(
        self,
        round_id: uuid.UUID,
        state: str | None = None,
        member_id: uuid.UUID | None = None,
    ) -> list[ObligationResponse]:
        rnd = await self._get_round(round_id)
        group = await self._get_group(rnd.group_id)
        today = self._get_group_today(group)

        query = (
            select(Obligation, Membership)
            .join(Membership, Obligation.membership_id == Membership.id)
            .where(Obligation.round_id == round_id)
            .order_by(Membership.member_no.asc())
        )
        if member_id:
            query = query.where(Obligation.membership_id == member_id)

        res = await self.session.execute(query)
        rows = res.all()

        responses = []
        for ob, m in rows:
            resp = self._to_obligation_response(ob, m, rnd.round_no, today)
            if state and resp.payment_state != state:
                continue
            responses.append(resp)

        return responses

    async def get_obligation(self, obligation_id: uuid.UUID) -> ObligationResponse:
        res = await self.session.execute(
            select(Obligation, Membership, Round)
            .join(Membership, Obligation.membership_id == Membership.id)
            .join(Round, Obligation.round_id == Round.id)
            .where(Obligation.id == obligation_id)
        )
        row = res.one_or_none()
        if row is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Obligation not found.")

        ob, m, rnd = row
        group = await self._get_group(ob.group_id)
        today = self._get_group_today(group)
        return self._to_obligation_response(ob, m, rnd.round_no, today)

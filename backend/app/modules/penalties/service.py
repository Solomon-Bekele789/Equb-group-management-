"""Service layer for Penalties module B08 (D03 B08, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, require_member, require_role
from app.core.clock import Clock, today_in
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, format_money, percent_of, quantize_money
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.group import Group, GroupSettings
from app.models.payment import Payment
from app.models.penalty import Penalty
from app.models.round import Obligation, Round
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.penalties.schemas import (
    PenaltyResponse,
    PenaltyRunResponse,
    PenaltyStatus,
    PenaltyType,
    PenaltyWaiveRequest,
)

_PENALTY_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}


def _to_response(p: Penalty) -> PenaltyResponse:
    return PenaltyResponse(
        id=p.id,
        group_id=p.group_id,
        obligation_id=p.obligation_id,
        period_key=p.period_key,
        type=cast(PenaltyType, p.type),
        rule_value=p.rule_value,
        amount=p.amount,
        reason=p.reason,
        status=cast(PenaltyStatus, p.status),
        applied_at=p.applied_at,
        waived_by=p.waived_by,
        waived_at=p.waived_at,
        waived_reason=p.waived_reason,
        approval_request_id=p.approval_request_id,
    )


def compute_penalty_step_amount(
    *,
    penalty_type: str,
    penalty_value: Decimal,
    base_amount: Decimal,
    penalty_cap: Decimal | None,
    already_applied: Decimal,
) -> Decimal:
    """Calculate the next penalty amount respecting optional cap and 2-decimal rounding."""
    raw = (
        quantize_money(penalty_value)
        if penalty_type == "fixed"
        else percent_of(base_amount, penalty_value)
    )
    if raw <= ZERO:
        return ZERO
    if penalty_cap is not None:
        cap = quantize_money(penalty_cap)
        headroom = max(ZERO, quantize_money(cap - quantize_money(already_applied)))
        return min(raw, headroom)
    return raw


class PenaltyService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        approvals: ApprovalService,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.approvals = approvals
        self.audit = audit

    async def apply_penalties(
        self,
        *,
        group_id: uuid.UUID | None = None,
        as_of_date: date | None = None,
    ) -> PenaltyRunResponse:
        """Apply once or recurring weekly penalties to overdue open obligations."""
        group_stmt = select(Group).where(Group.status == "active")
        if group_id is not None:
            group_stmt = group_stmt.where(Group.id == group_id)
        groups = list((await self.session.execute(group_stmt)).scalars().all())

        created_ids: list[uuid.UUID] = []
        now = self.clock.now()

        for group in groups:
            eval_date = as_of_date or today_in(self.clock, group.timezone)
            fallback_settings = (
                await self.session.execute(
                    select(GroupSettings).where(GroupSettings.group_id == group.id)
                )
            ).scalar_one_or_none()

            open_rounds = list(
                (
                    await self.session.execute(
                        select(Round).where(
                            Round.group_id == group.id,
                            Round.status == "open",
                        )
                    )
                )
                .scalars()
                .all()
            )
            for rnd in open_rounds:
                rules = rnd.rules_snapshot or {}
                enabled = bool(
                    rules.get(
                        "penalty_enabled",
                        fallback_settings.penalty_enabled if fallback_settings else False,
                    )
                )
                if not enabled:
                    continue

                p_type = rules.get(
                    "penalty_type",
                    fallback_settings.penalty_type if fallback_settings else None,
                )
                raw_val = rules.get(
                    "penalty_value",
                    str(fallback_settings.penalty_value)
                    if fallback_settings and fallback_settings.penalty_value is not None
                    else None,
                )
                if not p_type or raw_val is None:
                    continue

                p_val = quantize_money(Decimal(str(raw_val)))
                if p_val <= ZERO:
                    continue

                raw_cap = rules.get(
                    "penalty_cap",
                    str(fallback_settings.penalty_cap)
                    if fallback_settings and fallback_settings.penalty_cap is not None
                    else None,
                )
                p_cap = quantize_money(Decimal(str(raw_cap))) if raw_cap is not None else None
                recurring = bool(
                    rules.get(
                        "penalty_recurring",
                        fallback_settings.penalty_recurring if fallback_settings else False,
                    )
                )

                obs = list(
                    (
                        await self.session.execute(
                            select(Obligation)
                            .where(
                                Obligation.round_id == rnd.id,
                                Obligation.status == "open",
                            )
                            .with_for_update()
                        )
                    )
                    .scalars()
                    .all()
                )
                for ob in obs:
                    days_past_grace = (eval_date - ob.grace_ends_on).days
                    if days_past_grace < 1:
                        continue
                    total_due = quantize_money(ob.base_amount + ob.penalty_amount)
                    if ob.verified_amount >= total_due:
                        continue

                    existing_rows = list(
                        (
                            await self.session.execute(
                                select(Penalty).where(Penalty.obligation_id == ob.id)
                            )
                        )
                        .scalars()
                        .all()
                    )
                    existing_keys = {p.period_key for p in existing_rows}
                    applied_total = sum(
                        (p.amount for p in existing_rows if p.status == "applied"),
                        start=ZERO,
                    )

                    if recurring:
                        weeks = ((days_past_grace - 1) // 7) + 1
                        period_keys = [f"w{w}" for w in range(1, weeks + 1)]
                    else:
                        period_keys = ["once"]

                    for p_key in period_keys:
                        if p_key in existing_keys:
                            continue
                        step_amt = compute_penalty_step_amount(
                            penalty_type=str(p_type),
                            penalty_value=p_val,
                            base_amount=ob.base_amount,
                            penalty_cap=p_cap,
                            already_applied=applied_total,
                        )
                        if step_amt <= ZERO:
                            break
                        pen = Penalty(
                            id=uuid.uuid4(),
                            group_id=group.id,
                            obligation_id=ob.id,
                            period_key=p_key,
                            type=str(p_type),
                            rule_value=p_val,
                            amount=step_amt,
                            reason=f"Late contribution penalty ({p_key})",
                            status="applied",
                            applied_at=now,
                        )
                        self.session.add(pen)
                        existing_keys.add(p_key)
                        applied_total = quantize_money(applied_total + step_amt)
                        ob.penalty_amount = quantize_money(ob.penalty_amount + step_amt)
                        ob.version += 1
                        created_ids.append(pen.id)
                        if self.audit:
                            await self.audit.log(
                                action="penalty.applied",
                                entity_type="penalty",
                                entity_id=pen.id,
                                group_id=group.id,
                                actor_user_id=None,
                                actor_role="system",
                                after={
                                    "obligation_id": str(ob.id),
                                    "period_key": p_key,
                                    "amount": format_money(step_amt),
                                },
                            )

        await self.session.flush()
        return PenaltyRunResponse(applied_count=len(created_ids), penalty_ids=created_ids)

    async def list_group_penalties(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        status_filter: str | None = None,
    ) -> Page[PenaltyResponse]:
        ctx = await require_member(group_id, user, self.session)
        stmt = select(Penalty).where(Penalty.group_id == group_id)
        if ctx.role not in _PENALTY_READ_ROLES:
            stmt = stmt.join(Obligation, Obligation.id == Penalty.obligation_id).where(
                Obligation.membership_id == ctx.membership_id
            )
        if status_filter is not None:
            stmt = stmt.where(Penalty.status == status_filter)
        if page.cursor:
            c_applied_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_applied = datetime.fromisoformat(str(c_applied_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Penalty.applied_at < c_applied,
                    and_(Penalty.applied_at == c_applied, Penalty.id < c_id),
                )
            )
        stmt = stmt.order_by(Penalty.applied_at.desc(), Penalty.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        return build_page(
            [_to_response(p) for p in rows],
            page.limit,
            lambda p: (p.applied_at.isoformat(), str(p.id)),
        )

    async def list_obligation_penalties(
        self, obligation_id: uuid.UUID, user: CurrentUser
    ) -> list[PenaltyResponse]:
        ob = (
            await self.session.execute(select(Obligation).where(Obligation.id == obligation_id))
        ).scalar_one_or_none()
        if ob is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(ob.group_id, user, self.session)
        if ctx.role not in _PENALTY_READ_ROLES and ob.membership_id != ctx.membership_id:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        rows = list(
            (
                await self.session.execute(
                    select(Penalty)
                    .where(Penalty.obligation_id == obligation_id)
                    .order_by(Penalty.applied_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_response(p) for p in rows]

    async def _ensure_waivable(self, penalty: Penalty, ob: Obligation) -> None:
        if penalty.status == "waived":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Penalty has already been waived.",
            )
        paid_penalty = quantize_money(
            Decimal(
                str(
                    (
                        await self.session.execute(
                            select(func.coalesce(func.sum(Payment.penalty_amount), ZERO)).where(
                                Payment.obligation_id == ob.id,
                                Payment.status == "verified",
                            )
                        )
                    ).scalar_one()
                )
            )
        )
        applied_total = quantize_money(
            Decimal(
                str(
                    (
                        await self.session.execute(
                            select(func.coalesce(func.sum(Penalty.amount), ZERO)).where(
                                Penalty.obligation_id == ob.id,
                                Penalty.status == "applied",
                            )
                        )
                    ).scalar_one()
                )
            )
        )
        remaining_after_waive = max(ZERO, quantize_money(applied_total - penalty.amount))
        if paid_penalty > remaining_after_waive:
            raise AppError(ErrorCode.PENALTY_ALREADY_PAID)

    async def request_waive(
        self,
        penalty_id: uuid.UUID,
        user: CurrentUser,
        req: PenaltyWaiveRequest,
    ) -> ApprovalRequestResponse:
        penalty = (
            await self.session.execute(select(Penalty).where(Penalty.id == penalty_id))
        ).scalar_one_or_none()
        if penalty is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            penalty.group_id, {"owner", "treasurer"}, user, self.session, active_only=True
        )
        ob = (
            await self.session.execute(
                select(Obligation).where(Obligation.id == penalty.obligation_id)
            )
        ).scalar_one()
        await self._ensure_waivable(penalty, ob)

        return await self.approvals.create_request(
            group_id=penalty.group_id,
            action="penalty_waive",
            subject_type="penalty",
            subject_id=penalty.id,
            payload={
                "penalty_id": str(penalty.id),
                "obligation_id": str(ob.id),
                "amount": format_money(penalty.amount),
                "reason": req.reason,
            },
            requested_by=user.user_id,
            actor_role=ctx.role,
            reason=req.reason,
        )

    async def execute_waive(
        self,
        *,
        penalty_id: uuid.UUID,
        approval_request_id: uuid.UUID,
        waived_by: uuid.UUID,
        reason: str,
    ) -> dict[str, str]:
        stub = (
            await self.session.execute(select(Penalty).where(Penalty.id == penalty_id))
        ).scalar_one_or_none()
        if stub is None:
            raise AppError(ErrorCode.NOT_FOUND)

        ob = (
            await self.session.execute(
                select(Obligation).where(Obligation.id == stub.obligation_id).with_for_update()
            )
        ).scalar_one()
        penalty = (
            await self.session.execute(
                select(Penalty).where(Penalty.id == penalty_id).with_for_update()
            )
        ).scalar_one()
        await self._ensure_waivable(penalty, ob)

        now = self.clock.now()
        penalty.status = "waived"
        penalty.waived_by = waived_by
        penalty.waived_at = now
        penalty.waived_reason = reason
        penalty.approval_request_id = approval_request_id

        ob.penalty_amount = max(ZERO, quantize_money(ob.penalty_amount - penalty.amount))
        ob.version += 1
        if ob.verified_amount >= quantize_money(ob.base_amount + ob.penalty_amount):
            ob.status = "paid"
            ob.paid_at = ob.paid_at or now
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="penalty.waived",
                entity_type="penalty",
                entity_id=penalty.id,
                group_id=penalty.group_id,
                actor_user_id=waived_by,
                after={"amount": format_money(penalty.amount), "reason": reason},
            )
        return {"penalty_id": str(penalty.id), "status": "waived"}

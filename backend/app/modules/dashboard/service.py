"""Service layer for Dashboard module B18 (D03 B18)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import CurrentUser, MemberContext
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, quantize_money
from app.models.approval import ApprovalRequest
from app.models.audit import AuditLog
from app.models.group import Group
from app.models.ledger import LedgerEntry
from app.models.membership import Membership
from app.models.notification import Notification
from app.models.payment import Payment, Receipt
from app.models.payout import Payout
from app.models.round import Obligation, Round
from app.modules.dashboard.schemas import (
    MemberDashboardResponse,
    NextDeadlineItem,
    NextPayoutInfo,
    OfficerDashboardResponse,
    RecentActivityItem,
    RecentReceiptItem,
    UserOverviewGroupItem,
    UserOverviewResponse,
)


class DashboardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_group_dashboard(
        self,
        group_id: uuid.UUID,
        caller_membership: MemberContext | Membership,
    ) -> OfficerDashboardResponse | MemberDashboardResponse:
        group_res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = group_res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Group not found.")

        membership_id = (
            caller_membership.membership_id
            if isinstance(caller_membership, MemberContext)
            else caller_membership.id
        )
        is_officer = caller_membership.role in ("owner", "treasurer", "secretary", "auditor")

        # 1. Next payout info (shared by both views)
        next_payout_dto = None
        next_round_res = await self.session.execute(
            select(Round)
            .where(Round.group_id == group_id, Round.status.in_(["open", "scheduled"]))
            .options(selectinload(Round.recipient))
            .order_by(Round.round_no.asc())
        )
        upcoming_rounds = list(next_round_res.scalars().all())
        next_round = upcoming_rounds[0] if upcoming_rounds else None
        if next_round:
            gross_pool = group.contribution_amount * Decimal(group.rounds_total)
            recip = next_round.recipient
            next_payout_status = (
                await self.session.execute(
                    select(Payout.status).where(
                        Payout.round_id == next_round.id,
                        Payout.status != "cancelled",
                    )
                )
            ).scalar_one_or_none()
            next_payout_dto = NextPayoutInfo(
                round_no=next_round.round_no,
                recipient_membership_id=recip.id if recip else None,
                recipient_display_name=recip.display_name if recip else None,
                recipient_member_no=recip.member_no if recip else None,
                payout_date=next_round.due_on,
                expected_amount=gross_pool,
                status=next_payout_status or next_round.status,
            )

        # 2. Officer view
        if is_officer:
            tot_res = await self.session.execute(
                select(func.count(Membership.id)).where(
                    Membership.group_id == group_id,
                    Membership.status.in_(["pending", "active", "suspended"]),
                )
            )
            total_members = int(tot_res.scalar() or 0)

            act_res = await self.session.execute(
                select(func.count(Membership.id)).where(
                    Membership.group_id == group_id,
                    Membership.status == "active",
                )
            )
            active_members = int(act_res.scalar() or 0)

            open_res = await self.session.execute(
                select(Round)
                .where(Round.group_id == group_id, Round.status == "open")
                .order_by(Round.round_no.asc())
            )
            current_round = open_res.scalar_one_or_none()
            if current_round is None and next_round:
                current_round = next_round

            expected_curr = ZERO
            collected_curr = ZERO
            if current_round and current_round.status == "open":
                agg_curr = await self.session.execute(
                    select(
                        func.coalesce(
                            func.sum(Obligation.base_amount + Obligation.penalty_amount),
                            ZERO,
                        ),
                        func.coalesce(func.sum(Obligation.verified_amount), ZERO),
                    ).where(Obligation.round_id == current_round.id)
                )
                exp_val, col_val = agg_curr.one()
                expected_curr = quantize_money(Decimal(str(exp_val)))
                collected_curr = quantize_money(Decimal(str(col_val)))

            # Total collected across all rounds (equals collection report total_verified)
            total_collected_raw = (
                await self.session.execute(
                    select(func.coalesce(func.sum(Obligation.verified_amount), ZERO)).where(
                        Obligation.group_id == group_id
                    )
                )
            ).scalar_one()
            total_collected = quantize_money(Decimal(str(total_collected_raw)))

            # Total paid out (completed payouts)
            total_paid_raw = (
                await self.session.execute(
                    select(func.coalesce(func.sum(Payout.net_amount), ZERO)).where(
                        Payout.group_id == group_id,
                        Payout.status == "completed",
                    )
                )
            ).scalar_one()
            total_paid_out = quantize_money(Decimal(str(total_paid_raw)))

            # Ledger balance (equals cashbook / settlement balance)
            bal_raw = (
                await self.session.execute(
                    select(
                        func.coalesce(
                            func.sum(
                                case(
                                    (LedgerEntry.direction == "in", LedgerEntry.amount),
                                    else_=-LedgerEntry.amount,
                                )
                            ),
                            ZERO,
                        )
                    ).where(LedgerEntry.group_id == group_id)
                )
            ).scalar_one()
            ledger_balance = quantize_money(Decimal(str(bal_raw)))

            # Next three deadlines
            deadlines = [
                NextDeadlineItem(
                    round_no=r.round_no,
                    due_on=r.due_on,
                    grace_ends_on=r.grace_ends_on,
                    status=r.status,
                )
                for r in upcoming_rounds[:3]
            ]

            # Outstanding obligations across the group
            out_agg = await self.session.execute(
                select(
                    func.count(Obligation.id),
                    func.coalesce(
                        func.sum(
                            Obligation.base_amount
                            + Obligation.penalty_amount
                            - Obligation.verified_amount
                        ),
                        ZERO,
                    ),
                ).where(
                    Obligation.group_id == group_id,
                    Obligation.status == "open",
                    Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
                )
            )
            out_count, out_amount = out_agg.one()

            # Pending approvals count
            pending_app_cnt = int(
                (
                    await self.session.execute(
                        select(func.count(ApprovalRequest.id)).where(
                            ApprovalRequest.group_id == group_id,
                            ApprovalRequest.status == "pending",
                        )
                    )
                ).scalar_one()
                or 0
            )

            # Recent activity (safe audit events)
            logs_res = await self.session.execute(
                select(AuditLog)
                .where(AuditLog.group_id == group_id)
                .order_by(AuditLog.id.desc())
                .limit(10)
            )
            logs = logs_res.scalars().all()
            activity_items = [
                RecentActivityItem(
                    id=item.id,
                    action=item.action,
                    entity_type=item.entity_type,
                    actor_role=item.actor_role,
                    created_at=item.created_at,
                )
                for item in logs
            ]

            return OfficerDashboardResponse(
                role=caller_membership.role,
                total_members=total_members,
                active_members=active_members,
                current_round_no=current_round.round_no if current_round else None,
                current_round_status=current_round.status if current_round else None,
                expected_amount_current_round=expected_curr,
                collected_amount_current_round=collected_curr,
                total_collected=total_collected,
                total_paid_out=total_paid_out,
                ledger_balance=ledger_balance,
                next_three_deadlines=deadlines,
                outstanding_count=int(out_count or 0),
                outstanding_amount=quantize_money(Decimal(str(out_amount or ZERO))),
                pending_approvals_count=pending_app_cnt,
                next_payout=next_payout_dto,
                recent_activity=activity_items,
            )

        # 3. Regular Member view
        own_obs_res = await self.session.execute(
            select(Obligation)
            .where(
                Obligation.membership_id == membership_id,
                Obligation.status == "open",
                Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
            )
            .order_by(Obligation.due_on.asc())
        )
        own_obs = own_obs_res.scalars().all()

        next_due_date = None
        next_due_amount = None
        total_own_outstanding = ZERO
        if own_obs:
            first_ob = own_obs[0]
            next_due_date = first_ob.due_on
            next_due_amount = quantize_money(
                first_ob.base_amount + first_ob.penalty_amount - first_ob.verified_amount
            )
            total_own_outstanding = quantize_money(
                sum(
                    ((o.base_amount + o.penalty_amount - o.verified_amount) for o in own_obs),
                    start=ZERO,
                )
            )

        own_payout_round = None
        if caller_membership.payout_position:
            pr_res = await self.session.execute(
                select(Round).where(
                    Round.group_id == group_id,
                    Round.round_no == caller_membership.payout_position,
                )
            )
            own_payout_round = pr_res.scalar_one_or_none()

        receipt_rows = (
            await self.session.execute(
                select(Receipt, Payment.amount)
                .join(Payment, Payment.id == Receipt.payment_id)
                .where(
                    Payment.group_id == group_id,
                    Payment.membership_id == membership_id,
                )
                .order_by(Receipt.issued_at.desc())
                .limit(5)
            )
        ).all()
        recent_receipts = [
            RecentReceiptItem(
                receipt_id=rec.id,
                payment_id=rec.payment_id,
                receipt_no=rec.receipt_no,
                amount=quantize_money(amt),
                issued_at=rec.issued_at,
            )
            for rec, amt in receipt_rows
        ]

        return MemberDashboardResponse(
            role=caller_membership.role,
            own_next_due_date=next_due_date,
            own_next_due_amount=next_due_amount,
            own_outstanding_amount=total_own_outstanding,
            own_payout_position=caller_membership.payout_position,
            own_payout_round_no=own_payout_round.round_no if own_payout_round else None,
            own_payout_date=own_payout_round.due_on if own_payout_round else None,
            next_payout=next_payout_dto,
            recent_receipts=recent_receipts,
        )

    async def get_user_overview(self, user: CurrentUser) -> UserOverviewResponse:
        memberships_res = await self.session.execute(
            select(Membership, Group)
            .join(Group, Membership.group_id == Group.id)
            .where(
                Membership.user_id == user.user_id,
                Membership.status.in_(["active", "pending", "suspended"]),
            )
            .order_by(Group.created_at.desc())
        )
        rows = memberships_res.all()

        overview_items: list[UserOverviewGroupItem] = []
        for m, g in rows:
            obs_res = await self.session.execute(
                select(Obligation)
                .where(
                    Obligation.membership_id == m.id,
                    Obligation.status == "open",
                    Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
                )
                .order_by(Obligation.due_on.asc())
            )
            open_obs = obs_res.scalars().all()

            next_due_date = None
            next_due_amount = None
            total_out = ZERO
            if open_obs:
                first_ob = open_obs[0]
                next_due_date = first_ob.due_on
                next_due_amount = quantize_money(
                    first_ob.base_amount + first_ob.penalty_amount - first_ob.verified_amount
                )
                total_out = quantize_money(
                    sum(
                        ((o.base_amount + o.penalty_amount - o.verified_amount) for o in open_obs),
                        start=ZERO,
                    )
                )

            unread_cnt = int(
                (
                    await self.session.execute(
                        select(func.count(Notification.id)).where(
                            Notification.user_id == user.user_id,
                            Notification.group_id == g.id,
                            Notification.read_at.is_(None),
                        )
                    )
                ).scalar_one()
                or 0
            )

            overview_items.append(
                UserOverviewGroupItem(
                    group_id=g.id,
                    group_name=g.name,
                    group_no=g.group_no,
                    role=m.role,
                    status=m.status,
                    currency=g.currency,
                    next_due_date=next_due_date,
                    next_due_amount=next_due_amount,
                    outstanding_amount=total_out,
                    unread_count=unread_cnt,
                )
            )

        return UserOverviewResponse(groups=overview_items)

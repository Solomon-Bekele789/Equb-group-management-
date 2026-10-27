"""Service layer for Dashboard module B18 (D03 B18)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import CurrentUser
from app.core.errors import AppError, ErrorCode
from app.models.audit import AuditLog
from app.models.group import Group
from app.models.membership import Membership
from app.models.round import Obligation, Round
from app.modules.dashboard.schemas import (
    MemberDashboardResponse,
    NextPayoutInfo,
    OfficerDashboardResponse,
    RecentActivityItem,
    UserOverviewGroupItem,
    UserOverviewResponse,
)


class DashboardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_group_dashboard(
        self,
        group_id: uuid.UUID,
        caller_membership: Membership,
    ) -> OfficerDashboardResponse | MemberDashboardResponse:
        group_res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = group_res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Group not found.")

        is_officer = caller_membership.role in ("owner", "treasurer", "secretary", "auditor")

        # 1. Next payout info (shared by both views)
        next_payout_dto = None
        next_round_res = await self.session.execute(
            select(Round)
            .where(Round.group_id == group_id, Round.status.in_(["open", "scheduled"]))
            .options(selectinload(Round.recipient))
            .order_by(Round.round_no.asc())
        )
        next_round = next_round_res.scalars().first()
        if next_round:
            gross_pool = group.contribution_amount * Decimal(group.rounds_total)
            recip = next_round.recipient
            next_payout_dto = NextPayoutInfo(
                round_no=next_round.round_no,
                recipient_membership_id=recip.id if recip else None,
                recipient_display_name=recip.display_name if recip else None,
                recipient_member_no=recip.member_no if recip else None,
                payout_date=next_round.due_on,
                expected_amount=gross_pool,
            )

        # 2. Officer view
        if is_officer:
            # Member counts
            tot_res = await self.session.execute(
                select(func.count(Membership.id)).where(
                    Membership.group_id == group_id,
                    Membership.status.in_(["pending", "active", "suspended"]),
                )
            )
            total_members = tot_res.scalar() or 0

            act_res = await self.session.execute(
                select(func.count(Membership.id)).where(
                    Membership.group_id == group_id,
                    Membership.status == "active",
                )
            )
            active_members = act_res.scalar() or 0

            # Current round (open, or next scheduled)
            open_res = await self.session.execute(
                select(Round)
                .where(Round.group_id == group_id, Round.status == "open")
                .order_by(Round.round_no.asc())
            )
            current_round = open_res.scalar_one_or_none()
            if current_round is None and next_round:
                current_round = next_round

            expected_curr = Decimal("0.00")
            collected_curr = Decimal("0.00")
            if current_round and current_round.status == "open":
                agg_curr = await self.session.execute(
                    select(
                        func.coalesce(
                            func.sum(Obligation.base_amount + Obligation.penalty_amount),
                            Decimal("0.00"),
                        ),
                        func.coalesce(func.sum(Obligation.verified_amount), Decimal("0.00")),
                    ).where(Obligation.round_id == current_round.id)
                )
                expected_curr, collected_curr = agg_curr.one()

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
                        Decimal("0.00"),
                    ),
                ).where(
                    Obligation.group_id == group_id,
                    Obligation.status == "open",
                    Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
                )
            )
            out_count, out_amount = out_agg.one()

            # Recent activity (safe audit events)
            act_res = await self.session.execute(
                select(AuditLog)
                .where(AuditLog.group_id == group_id)
                .order_by(AuditLog.id.desc())
                .limit(10)
            )
            logs = act_res.scalars().all()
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
                outstanding_count=out_count or 0,
                outstanding_amount=out_amount or Decimal("0.00"),
                next_payout=next_payout_dto,
                recent_activity=activity_items,
            )

        # 3. Regular Member view
        own_obs_res = await self.session.execute(
            select(Obligation)
            .where(
                Obligation.membership_id == caller_membership.id,
                Obligation.status == "open",
                Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
            )
            .order_by(Obligation.due_on.asc())
        )
        own_obs = own_obs_res.scalars().all()

        next_due_date = None
        next_due_amount = None
        total_own_outstanding = Decimal("0.00")
        if own_obs:
            first_ob = own_obs[0]
            next_due_date = first_ob.due_on
            next_due_amount = (
                first_ob.base_amount + first_ob.penalty_amount - first_ob.verified_amount
            )
            total_own_outstanding = sum(
                (o.base_amount + o.penalty_amount - o.verified_amount) for o in own_obs
            )

        # Member's own payout round
        own_payout_round = None
        if caller_membership.payout_position:
            pr_res = await self.session.execute(
                select(Round).where(
                    Round.group_id == group_id,
                    Round.round_no == caller_membership.payout_position,
                )
            )
            own_payout_round = pr_res.scalar_one_or_none()

        return MemberDashboardResponse(
            role=caller_membership.role,
            own_next_due_date=next_due_date,
            own_next_due_amount=next_due_amount,
            own_outstanding_amount=total_own_outstanding,
            own_payout_position=caller_membership.payout_position,
            own_payout_round_no=own_payout_round.round_no if own_payout_round else None,
            own_payout_date=own_payout_round.due_on if own_payout_round else None,
            next_payout=next_payout_dto,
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
            total_out = Decimal("0.00")
            if open_obs:
                first_ob = open_obs[0]
                next_due_date = first_ob.due_on
                next_due_amount = (
                    first_ob.base_amount + first_ob.penalty_amount - first_ob.verified_amount
                )
                total_out = sum(
                    (o.base_amount + o.penalty_amount - o.verified_amount) for o in open_obs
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
                    unread_count=0,
                )
            )

        return UserOverviewResponse(groups=overview_items)

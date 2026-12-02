"""Service layer for Groups and Settings module B03 & B05 (D03 B03, B05, D06 §4)."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, MemberContext
from app.core.calendar import generate_round_dates
from app.core.clock import Clock, get_clock, today_in
from app.core.errors import AppError, ErrorCode, ErrorDetail
from app.models.approval import ApprovalPolicy
from app.models.draw import Draw
from app.models.group import Group, GroupCounter, GroupSettings, GroupSettingsHistory
from app.models.membership import Membership
from app.models.round import Round
from app.modules.groups.schemas import (
    ApprovalPoliciesResponse,
    ApprovalPoliciesUpdateRequest,
    ApprovalPolicyItem,
    DrawResponse,
    GroupCreateRequest,
    GroupResponse,
    GroupSettingsResponse,
    GroupSettingsUpdateRequest,
    GroupUpdateRequest,
    PayoutMethod,
    PayoutOrderItem,
    PayoutOrderResponse,
    PayoutOrderUpdateRequest,
)

_APPROVAL_ACTIONS = [
    "payout_approve",
    "ledger_adjustment",
    "expense_post",
    "penalty_waive",
    "payment_reverse",
    "rule_change_apply",
    "member_remove",
    "round_close_override",
    "reconciliation_accept",
    "group_close",
]


class GroupService:
    def __init__(
        self,
        session: AsyncSession,
        audit: AuditService | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.session = session
        self.audit = audit
        self.clock = clock or get_clock()

    def _to_settings_response(self, s: GroupSettings) -> GroupSettingsResponse:
        return GroupSettingsResponse(
            group_id=s.group_id,
            penalty_enabled=s.penalty_enabled,
            penalty_type=s.penalty_type,
            penalty_value=s.penalty_value,
            penalty_cap=s.penalty_cap,
            penalty_recurring=s.penalty_recurring,
            allow_partial_payments=s.allow_partial_payments,
            payout_requires_full_collection=s.payout_requires_full_collection,
            payout_deduction_type=s.payout_deduction_type,
            payout_deduction_value=s.payout_deduction_value,
            require_reconciliation_on_close=s.require_reconciliation_on_close,
            reminder_days=s.reminder_days,
            voting_required_for_rule_changes=s.voting_required_for_rule_changes,
            quorum_percent=s.quorum_percent,
            approval_threshold_percent=s.approval_threshold_percent,
            allow_member_join_requests=s.allow_member_join_requests,
            sms_enabled=s.sms_enabled,
            version=s.version,
        )

    def _to_group_response(self, g: Group, s: GroupSettings | None = None) -> GroupResponse:
        settings_resp = self._to_settings_response(s) if s else None
        return GroupResponse(
            id=g.id,
            group_no=g.group_no,
            name=g.name,
            description=g.description,
            status=g.status,  # type: ignore[arg-type]
            currency=g.currency,
            timezone=g.timezone,
            contribution_amount=g.contribution_amount,
            frequency=g.frequency,  # type: ignore[arg-type]
            interval_days=g.interval_days,
            schedule_calendar=g.schedule_calendar,  # type: ignore[arg-type]
            rounds_total=g.rounds_total,
            start_date=g.start_date,
            due_offset_days=g.due_offset_days,
            grace_days=g.grace_days,
            payout_method=g.payout_method,  # type: ignore[arg-type]
            created_by=g.created_by,
            activated_at=g.activated_at,
            completed_at=g.completed_at,
            archived_at=g.archived_at,
            version=g.version,
            created_at=g.created_at,
            settings=settings_resp,
        )

    async def create_group(self, user: CurrentUser, req: GroupCreateRequest) -> GroupResponse:
        now = datetime.now(UTC)

        # 1. Allocate group_no with row lock
        counter_res = await self.session.execute(
            select(GroupCounter).where(GroupCounter.id == 1).with_for_update()
        )
        counter = counter_res.scalar_one_or_none()
        if counter is None:
            counter = GroupCounter(id=1, last_group_no=0)
            self.session.add(counter)
            await self.session.flush()

        counter.last_group_no += 1
        group_no = f"EQ-{counter.last_group_no:06d}"

        # 2. Insert group
        group = Group(
            id=uuid.uuid4(),
            group_no=group_no,
            name=req.name,
            description=req.description,
            status="draft",
            currency=req.currency,
            timezone=req.timezone,
            contribution_amount=req.contribution_amount,
            frequency=req.frequency,
            interval_days=req.interval_days,
            schedule_calendar=req.schedule_calendar,
            rounds_total=req.rounds_total,
            start_date=req.start_date,
            due_offset_days=req.due_offset_days,
            grace_days=req.grace_days,
            payout_method=req.payout_method,
            created_by=user.user_id,
            version=1,
            created_at=now,
        )
        self.session.add(group)
        await self.session.flush()

        # 3. Insert default settings
        settings = GroupSettings(
            group_id=group.id,
            penalty_enabled=False,
            penalty_recurring=False,
            allow_partial_payments=True,
            payout_requires_full_collection=True,
            payout_deduction_type="none",
            payout_deduction_value=Decimal("0.00"),
            require_reconciliation_on_close=True,
            reminder_days=[3, 1, 0],
            voting_required_for_rule_changes=False,
            quorum_percent=50,
            approval_threshold_percent=50,
            allow_member_join_requests=True,
            sms_enabled=False,
            version=1,
            updated_by=user.user_id,
            updated_at=now,
        )
        self.session.add(settings)

        # 4. Insert default approval policies (D06 §4)
        for action in _APPROVAL_ACTIONS:
            roles = (
                ["owner"] if action in ("group_close", "member_remove") else ["owner", "treasurer"]
            )
            policy = ApprovalPolicy(
                group_id=group.id,
                action=action,
                required_count=1,
                approver_roles=roles,
            )
            self.session.add(policy)

        # 5. Insert creator as owner membership #1
        owner_member = Membership(
            id=uuid.uuid4(),
            group_id=group.id,
            user_id=user.user_id,
            member_no=1,
            display_name=user.display_name,
            phone=user.phone,
            role="owner",
            status="active",
            joined_at=now,
            version=1,
            created_at=now,
        )
        self.session.add(owner_member)

        # 6. Audit log
        if self.audit:
            await self.audit.log(
                action="group.create",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="owner",
                after={"name": group.name, "group_no": group.group_no},
            )

        await self.session.flush()
        return self._to_group_response(group, settings)

    async def get_group(self, group_id: uuid.UUID) -> GroupResponse:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        settings_res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        settings = settings_res.scalar_one_or_none()
        return self._to_group_response(group, settings)

    async def update_group(
        self, user: CurrentUser, group_id: uuid.UUID, req: GroupUpdateRequest
    ) -> GroupResponse:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status in ("completed", "archived"):
            raise AppError(
                ErrorCode.GROUP_NOT_ACTIVE,
                message="Completed or archived groups are read-only.",
            )

        if group.version != req.version:
            raise AppError(ErrorCode.CONFLICT)

        before = {
            "name": group.name,
            "description": group.description,
            "start_date": str(group.start_date),
            "due_offset_days": group.due_offset_days,
            "grace_days": group.grace_days,
        }

        if req.name is not None:
            group.name = req.name
        if req.description is not None:
            group.description = req.description

        if group.status == "draft":
            if req.start_date is not None:
                group.start_date = req.start_date
            if req.due_offset_days is not None:
                group.due_offset_days = req.due_offset_days
            if req.grace_days is not None:
                group.grace_days = req.grace_days
        elif (
            req.start_date is not None
            or req.due_offset_days is not None
            or req.grace_days is not None
        ):
            # Dates immutable after activation (D03 B03)
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Schedule parameters are immutable after group activation.",
            )

        group.version += 1
        group.updated_at = datetime.now(UTC)

        after = {
            "name": group.name,
            "description": group.description,
            "start_date": str(group.start_date),
            "due_offset_days": group.due_offset_days,
            "grace_days": group.grace_days,
        }

        if self.audit:
            await self.audit.log(
                action="group.update",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                before=before,
                after=after,
            )

        await self.session.flush()
        settings_res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        return self._to_group_response(group, settings_res.scalar_one_or_none())

    async def get_settings(self, group_id: uuid.UUID) -> GroupSettingsResponse:
        res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        s = res.scalar_one_or_none()
        if s is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return self._to_settings_response(s)

    async def update_settings(
        self, user: CurrentUser, group_id: uuid.UUID, req: GroupSettingsUpdateRequest
    ) -> GroupSettingsResponse:
        g_res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = g_res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        s_res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        s = s_res.scalar_one_or_none()
        if s is None:
            raise AppError(ErrorCode.NOT_FOUND)

        if s.version != req.version:
            raise AppError(ErrorCode.CONFLICT)

        if group.status != "draft":
            # After activation, settings changes require rule change flow (D03 B03)
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Group settings can only be edited directly in draft status.",
            )

        before = self._to_settings_response(s).model_dump(mode="json")

        for field, val in req.model_dump(exclude_unset=True).items():
            if field != "version" and val is not None:
                setattr(s, field, val)

        if s.penalty_enabled:
            if s.penalty_type not in ("fixed", "percentage"):
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="penalty_type is required when penalty_enabled is true.",
                )
            if s.penalty_value is None or s.penalty_value <= 0:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="penalty_value must be greater than 0 when penalty_enabled is true.",
                )
            if s.penalty_type == "percentage" and s.penalty_value > Decimal("100.00"):
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="Percentage penalty_value cannot exceed 100.",
                )
        if s.payout_deduction_type == "percentage" and (
            s.payout_deduction_value < 0 or s.payout_deduction_value > Decimal("100.00")
        ):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Percentage payout_deduction_value must be between 0 and 100.",
            )

        s.version += 1
        s.updated_by = user.user_id
        s.updated_at = self.clock.now()

        if self.audit:
            await self.audit.log(
                action="group.settings_updated",
                entity_type="group_settings",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="owner",
                before=before,
                after=self._to_settings_response(s).model_dump(mode="json"),
            )

        await self.session.flush()
        return self._to_settings_response(s)

    async def activate_group(self, user: CurrentUser, group_id: uuid.UUID) -> GroupResponse:
        now = datetime.now(UTC)
        g_res = await self.session.execute(
            select(Group).where(Group.id == group_id).with_for_update()
        )
        group = g_res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        if group.status != "draft":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        # Validate Preconditions (D03 B03)
        details: list[ErrorDetail] = []

        # 1. Active members count must equal rounds_total
        members_res = await self.session.execute(
            select(Membership).where(
                Membership.group_id == group_id,
                Membership.status == "active",
            )
        )
        active_members = members_res.scalars().all()
        if len(active_members) != group.rounds_total:
            details.append(
                ErrorDetail(
                    field="members",
                    issue_key="errors.activation.memberCountMismatch",
                )
            )

        # 2. Payout positions check
        recipients_by_pos: dict[int, uuid.UUID] = {}
        if group.payout_method == "fixed_rotation":
            for m in active_members:
                if (
                    m.payout_position is None
                    or m.payout_position < 1
                    or m.payout_position > group.rounds_total
                ):
                    details.append(
                        ErrorDetail(
                            field="payout_order",
                            issue_key="errors.activation.missingPayoutPosition",
                        )
                    )
                    break
                recipients_by_pos[m.payout_position] = m.id
        elif group.payout_method == "random_draw":
            draw_res = await self.session.execute(select(Draw).where(Draw.group_id == group_id))
            draw = draw_res.scalar_one_or_none()
            if draw is None:
                details.append(
                    ErrorDetail(
                        field="draw",
                        issue_key="errors.activation.drawNotExecuted",
                    )
                )
            else:
                ordered_ids = (
                    draw.result.get("order") or draw.result.get("ordered_member_ids") or []
                )
                for idx, m_id in enumerate(ordered_ids, start=1):
                    recipients_by_pos[idx] = uuid.UUID(m_id)

        # 3. Start date is today or later in group timezone
        local_today = today_in(self.clock, group.timezone)
        if group.start_date < local_today:
            details.append(
                ErrorDetail(
                    field="start_date",
                    issue_key="errors.activation.startDateInPast",
                )
            )

        # 4. At least two distinct users hold owner or treasurer role
        distinct_officer_users = {
            m.user_id
            for m in active_members
            if m.user_id is not None and m.role in ("owner", "treasurer")
        }
        if len(distinct_officer_users) < 2:
            details.append(
                ErrorDetail(
                    field="roles",
                    issue_key="errors.activation.minOfficersRequired",
                )
            )

        if details:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Activation preconditions failed",
                details=details,
            )

        # --- Perform Activation ---
        group.status = "active"
        group.activated_at = now
        group.version += 1

        # Generate scheduled rounds
        dates = generate_round_dates(
            start_date=group.start_date,
            rounds_total=group.rounds_total,
            frequency=group.frequency,
            interval_days=group.interval_days,
            schedule_calendar=group.schedule_calendar,
            due_offset_days=group.due_offset_days,
            grace_days=group.grace_days,
        )

        s_res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        settings = s_res.scalar_one_or_none()

        for round_no, (opens_on, due_on, grace_ends_on) in enumerate(dates, start=1):
            recipient_id = recipients_by_pos.get(round_no)
            r = Round(
                group_id=group.id,
                round_no=round_no,
                status="scheduled",
                opens_on=opens_on,
                due_on=due_on,
                grace_ends_on=grace_ends_on,
                recipient_membership_id=recipient_id,
                rules_snapshot={
                    "contribution_amount": str(group.contribution_amount),
                    "currency": group.currency,
                    "frequency": group.frequency,
                    "schedule_calendar": group.schedule_calendar,
                    "due_offset_days": group.due_offset_days,
                    "grace_days": group.grace_days,
                },
            )
            self.session.add(r)

        # Snapshot history version 1 (D06 §4)
        history = GroupSettingsHistory(
            group_id=group.id,
            version=1,
            snapshot={
                "group": {
                    "name": group.name,
                    "contribution_amount": str(group.contribution_amount),
                    "currency": group.currency,
                    "timezone": group.timezone,
                    "frequency": group.frequency,
                    "interval_days": group.interval_days,
                    "schedule_calendar": group.schedule_calendar,
                    "rounds_total": group.rounds_total,
                    "start_date": str(group.start_date),
                    "due_offset_days": group.due_offset_days,
                    "grace_days": group.grace_days,
                    "payout_method": group.payout_method,
                },
                "settings": self._to_settings_response(settings).model_dump(mode="json")
                if settings
                else {},
            },
            changed_by=user.user_id,
            changed_at=now,
        )
        self.session.add(history)

        if self.audit:
            await self.audit.log(
                action="group.activate",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="owner",
            )

        await self.session.flush()
        return self._to_group_response(group, settings)

    async def suspend_group(self, user: CurrentUser, group_id: uuid.UUID) -> GroupResponse:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "active":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        group.status = "suspended"
        group.version += 1

        if self.audit:
            await self.audit.log(
                action="group.suspend",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        s = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        return self._to_group_response(group, s.scalar_one_or_none())

    async def resume_group(self, user: CurrentUser, group_id: uuid.UUID) -> GroupResponse:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "suspended":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        group.status = "active"
        group.version += 1

        if self.audit:
            await self.audit.log(
                action="group.resume",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        s = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        return self._to_group_response(group, s.scalar_one_or_none())

    async def archive_group(self, user: CurrentUser, group_id: uuid.UUID) -> GroupResponse:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status not in ("draft", "completed"):
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        group.status = "archived"
        group.archived_at = datetime.now(UTC)
        group.version += 1

        if self.audit:
            await self.audit.log(
                action="group.archive",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        s = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        return self._to_group_response(group, s.scalar_one_or_none())

    async def get_approval_policies(self, group_id: uuid.UUID) -> ApprovalPoliciesResponse:
        res = await self.session.execute(
            select(ApprovalPolicy).where(ApprovalPolicy.group_id == group_id)
        )
        policies = res.scalars().all()
        return ApprovalPoliciesResponse(
            policies=[
                ApprovalPolicyItem(
                    action=p.action,
                    required_count=p.required_count,
                    approver_roles=p.approver_roles,
                )
                for p in policies
            ]
        )

    async def update_approval_policies(
        self,
        user: CurrentUser,
        group_id: uuid.UUID,
        req: ApprovalPoliciesUpdateRequest,
    ) -> ApprovalPoliciesResponse:
        g_res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = g_res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "draft":
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Approval policies can only be edited directly in draft status.",
            )

        allowed_approver_roles = {"owner", "treasurer", "secretary", "auditor"}
        for item in req.policies:
            if not item.approver_roles or not set(item.approver_roles).issubset(
                allowed_approver_roles
            ):
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="approver_roles must contain valid officer/auditor roles.",
                )
            res = await self.session.execute(
                select(ApprovalPolicy).where(
                    ApprovalPolicy.group_id == group_id,
                    ApprovalPolicy.action == item.action,
                )
            )
            policy = res.scalar_one_or_none()
            if policy:
                policy.required_count = item.required_count
                policy.approver_roles = item.approver_roles

        if self.audit:
            await self.audit.log(
                action="group.approval_policies_updated",
                entity_type="approval_policy",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="owner",
                after={"policies": [p.model_dump(mode="json") for p in req.policies]},
            )

        await self.session.flush()
        return await self.get_approval_policies(group_id)

    # --- Payout Order and Draws (D03 B05) ---

    async def _get_group(self, group_id: uuid.UUID) -> Group:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return group

    async def get_payout_order(
        self, group_id: uuid.UUID, caller_membership: MemberContext | Membership
    ) -> PayoutOrderResponse:
        group = await self._get_group(group_id)
        members_res = await self.session.execute(
            select(Membership)
            .where(Membership.group_id == group_id, Membership.status == "active")
            .order_by(Membership.payout_position.asc().nulls_last(), Membership.member_no.asc())
        )
        members = members_res.scalars().all()

        caller_user_id = (
            caller_membership.user.user_id
            if isinstance(caller_membership, MemberContext)
            else caller_membership.user_id
        )
        is_officer = caller_membership.role in ("owner", "treasurer", "secretary", "auditor")
        order_items = []
        for m in members:
            phone = m.phone if (is_officer or m.user_id == caller_user_id) else None
            order_items.append(
                PayoutOrderItem(
                    membership_id=m.id,
                    member_no=m.member_no,
                    display_name=m.display_name,
                    phone=phone,
                    payout_position=m.payout_position,
                )
            )

        is_complete = (
            len(members) == group.rounds_total
            and all(m.payout_position is not None for m in members)
            and sorted(m.payout_position for m in members if m.payout_position is not None)
            == list(range(1, group.rounds_total + 1))
        )

        return PayoutOrderResponse(
            group_id=group.id,
            payout_method=cast(PayoutMethod, group.payout_method),
            is_complete=is_complete,
            order=order_items,
        )

    async def set_payout_order(
        self, group_id: uuid.UUID, user: CurrentUser, req: PayoutOrderUpdateRequest
    ) -> PayoutOrderResponse:
        group = await self._get_group(group_id)
        if group.status != "draft":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Payout order can only be set while the group is in draft status.",
            )
        if group.payout_method != "fixed_rotation":
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Group payout method is not fixed_rotation.",
            )

        members_res = await self.session.execute(
            select(Membership).where(Membership.group_id == group_id, Membership.status == "active")
        )
        active_members = {m.id: m for m in members_res.scalars().all()}

        if len(req.member_ids) != group.rounds_total or len(req.member_ids) != len(active_members):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message=(
                    f"Payout order list must contain exactly {group.rounds_total} active members."
                ),
            )

        seen_ids = set()
        for m_id in req.member_ids:
            if m_id not in active_members:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message=f"Member {m_id} is not an active member of this group.",
                )
            if m_id in seen_ids:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message=f"Duplicate member {m_id} in payout order.",
                )
            seen_ids.add(m_id)

        for pos, m_id in enumerate(req.member_ids, start=1):
            active_members[m_id].payout_position = pos

        if self.audit:
            await self.audit.log(
                action="payout_order.set",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="owner",
                after={"order": [str(mid) for mid in req.member_ids]},
            )

        await self.session.flush()

        caller_m_res = await self.session.execute(
            select(Membership).where(
                Membership.group_id == group_id, Membership.user_id == user.user_id
            )
        )
        caller_m = caller_m_res.scalar_one()
        return await self.get_payout_order(group_id, caller_m)

    async def execute_draw(self, group_id: uuid.UUID, user: CurrentUser) -> DrawResponse:
        group = await self._get_group(group_id)
        if group.status != "draft":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Draw can only be executed while the group is in draft status.",
            )
        if group.payout_method != "random_draw":
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Group payout method is not random_draw.",
            )

        existing_draw_res = await self.session.execute(
            select(Draw).where(Draw.group_id == group_id)
        )
        if existing_draw_res.scalar_one_or_none() is not None:
            raise AppError(
                ErrorCode.DRAW_ALREADY_DONE,
                message="A draw has already been executed for this group.",
            )

        members_res = await self.session.execute(
            select(Membership).where(Membership.group_id == group_id, Membership.status == "active")
        )
        active_members = list(members_res.scalars().all())
        if len(active_members) != group.rounds_total:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message=(
                    f"Group must have exactly {group.rounds_total} active members to execute draw."
                ),
            )

        rng = secrets.SystemRandom()
        shuffled_members = list(active_members)
        rng.shuffle(shuffled_members)

        ordered_ids = [str(m.id) for m in shuffled_members]
        canonical_json = json.dumps(ordered_ids, separators=(",", ":"))
        result_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

        now = datetime.now(UTC)
        draw = Draw(
            id=uuid.uuid4(),
            group_id=group.id,
            executed_by=user.user_id,
            executed_at=now,
            result={"order": ordered_ids},
            result_hash=result_hash,
            created_at=now,
        )
        self.session.add(draw)

        for pos, m in enumerate(shuffled_members, start=1):
            m.payout_position = pos

        if self.audit:
            await self.audit.log(
                action="draw.executed",
                entity_type="draw",
                entity_id=draw.id,
                group_id=group.id,
                actor_user_id=user.user_id,
                actor_role="owner",
                after={"draw_id": str(draw.id), "result_hash": result_hash},
            )

        await self.session.flush()

        return DrawResponse(
            id=draw.id,
            group_id=draw.group_id,
            executed_by=draw.executed_by,
            executed_at=draw.executed_at,
            result=draw.result,
            result_hash=draw.result_hash,
            created_at=draw.created_at,
        )

    async def get_draw(self, group_id: uuid.UUID) -> DrawResponse:
        res = await self.session.execute(select(Draw).where(Draw.group_id == group_id))
        draw = res.scalar_one_or_none()
        if draw is None:
            raise AppError(ErrorCode.NOT_FOUND, message="No draw found for this group.")
        return DrawResponse(
            id=draw.id,
            group_id=draw.group_id,
            executed_by=draw.executed_by,
            executed_at=draw.executed_at,
            result=draw.result,
            result_hash=draw.result_hash,
            created_at=draw.created_at,
        )

"""Service layer for Polls, Votes & Rule Changes B14 (D03 B14)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import (
    CurrentUser,
    require_active_member,
    require_member,
    require_role,
    require_writable_group,
)
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.money import quantize_money
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.approval import ApprovalPolicy
from app.models.group import Group, GroupSettings, GroupSettingsHistory
from app.models.membership import Membership
from app.models.poll import Poll, PollOption, RuleChange, Vote
from app.models.round import Round
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.governance.schemas import (
    PollCreateRequest,
    PollKind,
    PollOptionResponse,
    PollResponse,
    PollResultResponse,
    PollStatus,
    RuleChangeCreateRequest,
    RuleChangeResponse,
    RuleChangeStatus,
    VoteCastRequest,
    VoteChoice,
    VoteResponse,
)

_CHANGEABLE_GROUP_FIELDS = {"contribution_amount", "due_offset_days", "grace_days"}
_CHANGEABLE_SETTINGS_FIELDS = {
    "penalty_enabled",
    "penalty_type",
    "penalty_value",
    "penalty_cap",
    "penalty_recurring",
    "allow_partial_payments",
    "payout_requires_full_collection",
    "payout_deduction_type",
    "payout_deduction_value",
    "require_reconciliation_on_close",
    "reminder_days",
    "quorum_percent",
    "approval_threshold_percent",
    "voting_required_for_rule_changes",
    "sms_enabled",
}
_ALL_CHANGEABLE_KEYS = (
    _CHANGEABLE_GROUP_FIELDS | _CHANGEABLE_SETTINGS_FIELDS | {"approval_policies"}
)
_MIN_POLL_DURATION = timedelta(hours=1)
_MAX_POLL_DURATION = timedelta(days=30)


def validate_rule_change_payload(changes: dict[str, Any]) -> None:
    """Validate that every key in a rule-change payload is allowed per D03 B14."""
    if not changes:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            message="Rule change payload must include at least one field.",
        )
    disallowed = set(changes.keys()) - _ALL_CHANGEABLE_KEYS
    if disallowed:
        raise AppError(
            ErrorCode.RULE_VIOLATION,
            message=f"These group rules cannot be modified after creation: {sorted(disallowed)}",
        )


def _snapshot_group(group: Group, settings: GroupSettings | None) -> dict[str, Any]:
    return {
        "contribution_amount": str(group.contribution_amount),
        "currency": group.currency,
        "frequency": group.frequency,
        "interval_days": group.interval_days,
        "schedule_calendar": group.schedule_calendar,
        "rounds_total": group.rounds_total,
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
        "payout_requires_full_collection": (
            settings.payout_requires_full_collection if settings else True
        ),
        "payout_deduction_type": settings.payout_deduction_type if settings else "none",
        "payout_deduction_value": str(settings.payout_deduction_value) if settings else "0.00",
        "require_reconciliation_on_close": (
            settings.require_reconciliation_on_close if settings else True
        ),
        "reminder_days": list(settings.reminder_days) if settings else [3, 1, 0],
        "quorum_percent": settings.quorum_percent if settings else 50,
        "approval_threshold_percent": settings.approval_threshold_percent if settings else 50,
        "voting_required_for_rule_changes": (
            settings.voting_required_for_rule_changes if settings else False
        ),
        "sms_enabled": settings.sms_enabled if settings else False,
    }


def _to_rule_change_response(rc: RuleChange) -> RuleChangeResponse:
    return RuleChangeResponse(
        id=rc.id,
        group_id=rc.group_id,
        poll_id=rc.poll_id,
        proposed_by=rc.proposed_by,
        changes=rc.changes,
        status=cast(RuleChangeStatus, rc.status),
        effective_from_round_no=rc.effective_from_round_no,
        applied_by=rc.applied_by,
        applied_at=rc.applied_at,
        created_at=rc.created_at,
    )


class GovernanceService:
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

    async def _build_poll_responses(
        self, polls: list[Poll], caller_membership_id: uuid.UUID | None
    ) -> list[PollResponse]:
        if not polls:
            return []
        poll_ids = [p.id for p in polls]
        options = list(
            (
                await self.session.execute(
                    select(PollOption)
                    .where(PollOption.poll_id.in_(poll_ids))
                    .order_by(PollOption.sort.asc())
                )
            )
            .scalars()
            .all()
        )
        votes = list(
            (await self.session.execute(select(Vote).where(Vote.poll_id.in_(poll_ids))))
            .scalars()
            .all()
        )
        opt_counts: dict[uuid.UUID, int] = {}
        my_vote_map: dict[uuid.UUID, dict[str, Any]] = {}
        for v in votes:
            if v.option_id is not None:
                opt_counts[v.option_id] = opt_counts.get(v.option_id, 0) + 1
            if caller_membership_id is not None and v.membership_id == caller_membership_id:
                my_vote_map[v.poll_id] = {
                    "choice": v.choice,
                    "option_id": str(v.option_id) if v.option_id else None,
                    "cast_at": v.cast_at.isoformat(),
                }

        opt_by_poll: dict[uuid.UUID, list[PollOptionResponse]] = {}
        for o in options:
            opt_by_poll.setdefault(o.poll_id, []).append(
                PollOptionResponse(
                    id=o.id,
                    label=o.label,
                    sort=o.sort,
                    votes_count=opt_counts.get(o.id, 0),
                )
            )

        return [
            PollResponse(
                id=p.id,
                group_id=p.group_id,
                kind=cast(PollKind, p.kind),
                title=p.title,
                description=p.description,
                status=cast(PollStatus, p.status),
                opens_at=p.opens_at,
                closes_at=p.closes_at,
                quorum_percent=p.quorum_percent,
                threshold_percent=p.threshold_percent,
                eligible_count=p.eligible_count,
                rule_change_id=p.rule_change_id,
                proposed_changes=p.proposed_changes,
                result=p.result,
                result_reason=p.result_reason,
                created_by=p.created_by,
                closed_at=p.closed_at,
                created_at=p.created_at,
                options=opt_by_poll.get(p.id, []),
                my_vote=my_vote_map.get(p.id),
            )
            for p in polls
        ]

    async def list_polls(
        self, group_id: uuid.UUID, user: CurrentUser, *, page: PageParams
    ) -> Page[PollResponse]:
        ctx = await require_member(group_id, user, self.session)
        stmt = select(Poll).where(Poll.group_id == group_id)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Poll.created_at < c_created,
                    and_(Poll.created_at == c_created, Poll.id < c_id),
                )
            )
        stmt = stmt.order_by(Poll.created_at.desc(), Poll.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        items = await self._build_poll_responses(rows, ctx.membership_id)
        return build_page(items, page.limit, lambda p: (p.created_at.isoformat(), str(p.id)))

    async def create_poll(
        self, group_id: uuid.UUID, user: CurrentUser, req: PollCreateRequest
    ) -> PollResponse:
        allowed_roles = (
            {"owner", "secretary", "treasurer"}
            if req.kind == "proposal"
            else {"owner", "secretary"}
        )
        ctx = await require_role(group_id, allowed_roles, user, self.session, active_only=True)
        await require_writable_group(group_id, self.session)

        now = self.clock.now()
        delta = req.closes_at - now
        if delta < _MIN_POLL_DURATION or delta > _MAX_POLL_DURATION:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Poll closes_at must be between 1 hour and 30 days from now.",
            )

        if req.kind == "poll":
            if len(req.options) < 2 or len(req.options) > 10:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="Polls require between 2 and 10 options.",
                )
            if req.proposed_changes is not None:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="Only proposals may carry rule changes.",
                )
        elif req.proposed_changes is not None:
            validate_rule_change_payload(req.proposed_changes)

        settings = (
            await self.session.execute(
                select(GroupSettings).where(GroupSettings.group_id == group_id)
            )
        ).scalar_one_or_none()
        quorum = settings.quorum_percent if settings else 50
        threshold = settings.approval_threshold_percent if settings else 50

        eligible_count = int(
            (
                await self.session.execute(
                    select(func.count(Membership.id)).where(
                        Membership.group_id == group_id,
                        Membership.status == "active",
                    )
                )
            ).scalar_one()
        )

        poll = Poll(
            id=uuid.uuid4(),
            group_id=group_id,
            kind=req.kind,
            title=req.title,
            description=req.description,
            status="open",
            opens_at=now,
            closes_at=req.closes_at,
            quorum_percent=quorum,
            threshold_percent=threshold,
            eligible_count=max(1, eligible_count),
            proposed_changes=req.proposed_changes,
            created_by=user.user_id,
            created_at=now,
        )
        self.session.add(poll)
        await self.session.flush()

        for idx, label in enumerate(req.options):
            self.session.add(PollOption(id=uuid.uuid4(), poll_id=poll.id, label=label, sort=idx))
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="poll.created",
                entity_type="poll",
                entity_id=poll.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"kind": poll.kind, "title": poll.title},
            )
        return (await self._build_poll_responses([poll], ctx.membership_id))[0]

    async def get_poll(self, poll_id: uuid.UUID, user: CurrentUser) -> PollResponse:
        poll = (
            await self.session.execute(select(Poll).where(Poll.id == poll_id))
        ).scalar_one_or_none()
        if poll is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(poll.group_id, user, self.session)
        return (await self._build_poll_responses([poll], ctx.membership_id))[0]

    async def cast_vote(
        self, poll_id: uuid.UUID, user: CurrentUser, req: VoteCastRequest
    ) -> VoteResponse:
        poll = (
            await self.session.execute(select(Poll).where(Poll.id == poll_id).with_for_update())
        ).scalar_one_or_none()
        if poll is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_active_member(poll.group_id, user, self.session)

        now = self.clock.now()
        if poll.status != "open" or now >= poll.closes_at:
            raise AppError(ErrorCode.POLL_CLOSED)

        if poll.kind == "poll":
            if req.option_id is None or req.choice is not None:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="Option polls require option_id.",
                )
            valid_opt = (
                await self.session.execute(
                    select(PollOption.id).where(
                        PollOption.id == req.option_id,
                        PollOption.poll_id == poll.id,
                    )
                )
            ).first()
            if valid_opt is None:
                raise AppError(ErrorCode.NOT_FOUND, message="Poll option not found.")
        else:
            if req.choice is None or req.option_id is not None:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="Proposals require choice ('yes', 'no', or 'abstain').",
                )

        existing = (
            await self.session.execute(
                select(Vote).where(
                    Vote.poll_id == poll.id,
                    Vote.membership_id == ctx.membership_id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = Vote(
                poll_id=poll.id,
                membership_id=ctx.membership_id,
                choice=req.choice,
                option_id=req.option_id,
                cast_at=now,
            )
            self.session.add(existing)
        else:
            existing.choice = req.choice
            existing.option_id = req.option_id
            existing.changed_at = now
        await self.session.flush()

        # Early close check if every eligible active member has cast a vote
        cast_count = int(
            (
                await self.session.execute(
                    select(func.count(Vote.membership_id)).where(Vote.poll_id == poll.id)
                )
            ).scalar_one()
        )
        if cast_count >= poll.eligible_count:
            await self._finalize_poll(poll, now)

        return VoteResponse(
            poll_id=existing.poll_id,
            membership_id=existing.membership_id,
            choice=cast(VoteChoice | None, existing.choice),
            option_id=existing.option_id,
            cast_at=existing.cast_at,
            changed_at=existing.changed_at,
        )

    async def _finalize_poll(self, poll: Poll, now: datetime) -> PollResultResponse:
        votes = list(
            (await self.session.execute(select(Vote).where(Vote.poll_id == poll.id)))
            .scalars()
            .all()
        )
        total_cast = len(votes)
        quorum_met = poll.eligible_count > 0 and (total_cast * 100) >= (
            poll.eligible_count * poll.quorum_percent
        )

        breakdown: dict[str, int] = {}
        result_reason: str | None = None
        if poll.kind == "proposal":
            yes = sum(1 for v in votes if v.choice == "yes")
            no = sum(1 for v in votes if v.choice == "no")
            abstain = sum(1 for v in votes if v.choice == "abstain")
            breakdown = {"yes": yes, "no": no, "abstain": abstain}
            decided = yes + no
            if not quorum_met:
                poll.status = "rejected"
                result_reason = "quorum_not_met"
            elif decided == 0 or (yes * 100) <= (decided * poll.threshold_percent):
                # Strictly greater than threshold_percent per D03 B14
                poll.status = "rejected"
                result_reason = "threshold_not_met"
            else:
                poll.status = "passed"
                if poll.proposed_changes:
                    rc = RuleChange(
                        id=uuid.uuid4(),
                        group_id=poll.group_id,
                        poll_id=poll.id,
                        proposed_by=poll.created_by,
                        changes=poll.proposed_changes,
                        status="pending_application",
                        created_at=now,
                    )
                    self.session.add(rc)
                    await self.session.flush()
                    poll.rule_change_id = rc.id
        else:
            for v in votes:
                k = str(v.option_id) if v.option_id else "unknown"
                breakdown[k] = breakdown.get(k, 0) + 1
            if not quorum_met:
                poll.status = "rejected"
                result_reason = "quorum_not_met"
            else:
                poll.status = "passed"

        poll.closed_at = now
        poll.result_reason = result_reason
        poll.result = {
            "total_cast": total_cast,
            "eligible_count": poll.eligible_count,
            "quorum_met": quorum_met,
            "breakdown": breakdown,
        }
        await self.session.flush()
        return PollResultResponse(
            poll_id=poll.id,
            status=cast(PollStatus, poll.status),
            eligible_count=poll.eligible_count,
            total_cast=total_cast,
            quorum_percent=poll.quorum_percent,
            threshold_percent=poll.threshold_percent,
            quorum_met=quorum_met,
            result_reason=result_reason,
            breakdown=breakdown,
        )

    async def cancel_poll(self, poll_id: uuid.UUID, user: CurrentUser) -> PollResponse:
        poll = (
            await self.session.execute(select(Poll).where(Poll.id == poll_id).with_for_update())
        ).scalar_one_or_none()
        if poll is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            poll.group_id, {"owner", "secretary", "treasurer"}, user, self.session, active_only=True
        )
        if poll.status != "open":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        poll.status = "cancelled"
        poll.closed_at = self.clock.now()
        await self.session.flush()
        return (await self._build_poll_responses([poll], ctx.membership_id))[0]

    async def get_poll_result(self, poll_id: uuid.UUID, user: CurrentUser) -> PollResultResponse:
        poll = (
            await self.session.execute(select(Poll).where(Poll.id == poll_id))
        ).scalar_one_or_none()
        if poll is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_member(poll.group_id, user, self.session)
        votes = list(
            (await self.session.execute(select(Vote).where(Vote.poll_id == poll.id)))
            .scalars()
            .all()
        )
        total_cast = len(votes)
        quorum_met = poll.eligible_count > 0 and (total_cast * 100) >= (
            poll.eligible_count * poll.quorum_percent
        )
        breakdown = (
            dict(poll.result.get("breakdown", {}))
            if poll.result
            else {
                "yes": sum(1 for v in votes if v.choice == "yes"),
                "no": sum(1 for v in votes if v.choice == "no"),
                "abstain": sum(1 for v in votes if v.choice == "abstain"),
            }
        )
        return PollResultResponse(
            poll_id=poll.id,
            status=cast(PollStatus, poll.status),
            eligible_count=poll.eligible_count,
            total_cast=total_cast,
            quorum_percent=poll.quorum_percent,
            threshold_percent=poll.threshold_percent,
            quorum_met=quorum_met,
            result_reason=poll.result_reason,
            breakdown=breakdown,
        )

    async def list_rule_changes(
        self, group_id: uuid.UUID, user: CurrentUser
    ) -> list[RuleChangeResponse]:
        await require_member(group_id, user, self.session)
        rows = list(
            (
                await self.session.execute(
                    select(RuleChange)
                    .where(RuleChange.group_id == group_id)
                    .order_by(RuleChange.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_rule_change_response(r) for r in rows]

    async def create_direct_rule_change(
        self, group_id: uuid.UUID, user: CurrentUser, req: RuleChangeCreateRequest
    ) -> RuleChangeResponse:
        ctx = await require_role(group_id, {"owner"}, user, self.session, active_only=True)
        await require_writable_group(group_id, self.session)
        settings = (
            await self.session.execute(
                select(GroupSettings).where(GroupSettings.group_id == group_id)
            )
        ).scalar_one_or_none()
        if settings and settings.voting_required_for_rule_changes:
            raise AppError(
                ErrorCode.APPROVAL_REQUIRED,
                message="This group requires a passed member vote to propose rule changes.",
            )
        validate_rule_change_payload(req.changes)
        rc = RuleChange(
            id=uuid.uuid4(),
            group_id=group_id,
            poll_id=None,
            proposed_by=user.user_id,
            changes=req.changes,
            status="pending_application",
            created_at=self.clock.now(),
        )
        self.session.add(rc)
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="rule_change.created",
                entity_type="rule_change",
                entity_id=rc.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after=req.changes,
            )
        return _to_rule_change_response(rc)

    async def request_apply_rule_change(
        self, rule_change_id: uuid.UUID, user: CurrentUser
    ) -> ApprovalRequestResponse:
        rc = (
            await self.session.execute(select(RuleChange).where(RuleChange.id == rule_change_id))
        ).scalar_one_or_none()
        if rc is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(rc.group_id, {"owner"}, user, self.session, active_only=True)
        if rc.status != "pending_application":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        validate_rule_change_payload(rc.changes)

        return await self.approvals.create_request(
            group_id=rc.group_id,
            action="rule_change_apply",
            subject_type="rule_change",
            subject_id=rc.id,
            payload={"rule_change_id": str(rc.id), "changes": rc.changes},
            requested_by=user.user_id,
            actor_role=ctx.role,
            reason="Apply rule change to future scheduled rounds",
        )

    async def execute_apply_rule_change(
        self, *, rule_change_id: uuid.UUID, applied_by: uuid.UUID
    ) -> dict[str, Any]:
        rc = (
            await self.session.execute(
                select(RuleChange).where(RuleChange.id == rule_change_id).with_for_update()
            )
        ).scalar_one_or_none()
        if rc is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if rc.status != "pending_application":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        validate_rule_change_payload(rc.changes)

        group = (
            await self.session.execute(
                select(Group).where(Group.id == rc.group_id).with_for_update()
            )
        ).scalar_one()
        settings = (
            await self.session.execute(
                select(GroupSettings).where(GroupSettings.group_id == rc.group_id).with_for_update()
            )
        ).scalar_one_or_none()

        for k, v in rc.changes.items():
            if k == "contribution_amount":
                group.contribution_amount = quantize_money(Decimal(str(v)))
            elif k in ("due_offset_days", "grace_days"):
                setattr(group, k, int(v))
            elif k == "approval_policies" and isinstance(v, list):
                for item in v:
                    pol = (
                        await self.session.execute(
                            select(ApprovalPolicy).where(
                                ApprovalPolicy.group_id == group.id,
                                ApprovalPolicy.action == item["action"],
                            )
                        )
                    ).scalar_one_or_none()
                    if pol is not None:
                        pol.required_count = int(item["required_count"])
                        pol.approver_roles = list(item["approver_roles"])
            elif settings is not None and k in _CHANGEABLE_SETTINGS_FIELDS:
                if k in ("penalty_value", "penalty_cap", "payout_deduction_value"):
                    setattr(
                        settings,
                        k,
                        quantize_money(Decimal(str(v))) if v is not None else None,
                    )
                else:
                    setattr(settings, k, v)

        # Next future scheduled round (open rounds stay unaffected!)
        next_sched = (
            await self.session.execute(
                select(func.min(Round.round_no)).where(
                    Round.group_id == group.id,
                    Round.status == "scheduled",
                )
            )
        ).scalar_one()
        max_ver = int(
            (
                await self.session.execute(
                    select(func.coalesce(func.max(GroupSettingsHistory.version), 0)).where(
                        GroupSettingsHistory.group_id == group.id
                    )
                )
            ).scalar_one()
        )
        now = self.clock.now()
        self.session.add(
            GroupSettingsHistory(
                id=uuid.uuid4(),
                group_id=group.id,
                version=max_ver + 1,
                snapshot=_snapshot_group(group, settings),
                changed_by=applied_by,
                rule_change_id=rc.id,
                changed_at=now,
            )
        )
        rc.status = "applied"
        rc.effective_from_round_no = next_sched
        rc.applied_by = applied_by
        rc.applied_at = now
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="rule_change.applied",
                entity_type="rule_change",
                entity_id=rc.id,
                group_id=group.id,
                actor_user_id=applied_by,
                after={
                    "effective_from_round_no": next_sched,
                    "history_version": max_ver + 1,
                },
            )
        return {
            "rule_change_id": str(rc.id),
            "status": "applied",
            "effective_from_round_no": next_sched,
        }

    async def cancel_rule_change(
        self, rule_change_id: uuid.UUID, user: CurrentUser
    ) -> RuleChangeResponse:
        rc = (
            await self.session.execute(select(RuleChange).where(RuleChange.id == rule_change_id))
        ).scalar_one_or_none()
        if rc is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(rc.group_id, {"owner"}, user, self.session, active_only=True)
        if rc.status != "pending_application":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        rc.status = "cancelled"
        await self.session.flush()
        return _to_rule_change_response(rc)


async def close_due_polls(session: AsyncSession, clock: Clock) -> int:
    """Batch job helper: finalize open polls whose ``closes_at <= now``."""
    now = clock.now()
    due_polls = list(
        (
            await session.execute(
                select(Poll).where(Poll.status == "open", Poll.closes_at <= now).with_for_update()
            )
        )
        .scalars()
        .all()
    )
    if not due_polls:
        return 0
    svc = GovernanceService(session, clock, ApprovalService(session, clock))
    for poll in due_polls:
        await svc._finalize_poll(poll, now)
    await session.flush()
    return len(due_polls)

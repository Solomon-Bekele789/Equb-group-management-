"""Service layer for multi-signature approvals B11 (D03 B11, D06 §6)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta
from typing import Any, cast

import orjson
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import (
    CurrentUser,
    check_roles,
    require_member,
    require_role,
)
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.approval import ApprovalDecision, ApprovalPolicy, ApprovalRequest
from app.models.membership import Membership
from app.modules.approvals.registry import get_handler
from app.modules.approvals.schemas import (
    ApprovalDecideRequest,
    ApprovalDecisionResponse,
    ApprovalDecisionValue,
    ApprovalRequestResponse,
    ApprovalStatus,
)

DEFAULT_APPROVER_ROLES = ["owner", "treasurer"]
DEFAULT_REQUIRED_COUNT = 1
DEFAULT_TTL_DAYS = 7
_FULL_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash of an approval payload."""
    serialized = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
    return hashlib.sha256(serialized).hexdigest()


class ApprovalService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.audit = audit

    async def _build_responses(
        self, requests: list[ApprovalRequest]
    ) -> list[ApprovalRequestResponse]:
        if not requests:
            return []
        req_ids = [r.id for r in requests]
        decs = list(
            (
                await self.session.execute(
                    select(ApprovalDecision)
                    .where(ApprovalDecision.request_id.in_(req_ids))
                    .order_by(ApprovalDecision.decided_at.asc())
                )
            )
            .scalars()
            .all()
        )
        dec_map: dict[uuid.UUID, list[ApprovalDecision]] = {}
        for d in decs:
            dec_map.setdefault(d.request_id, []).append(d)

        out: list[ApprovalRequestResponse] = []
        for r in requests:
            r_decs = dec_map.get(r.id, [])
            approves = sum(1 for d in r_decs if d.decision == "approve")
            rejects = sum(1 for d in r_decs if d.decision == "reject")
            out.append(
                ApprovalRequestResponse(
                    id=r.id,
                    group_id=r.group_id,
                    action=r.action,
                    subject_type=r.subject_type,
                    subject_id=r.subject_id,
                    payload=r.payload,
                    payload_hash=r.payload_hash,
                    requested_by=r.requested_by,
                    status=cast(ApprovalStatus, r.status),
                    required_count=r.required_count,
                    approve_count=approves,
                    reject_count=rejects,
                    reason=r.reason,
                    expires_at=r.expires_at,
                    executed_at=r.executed_at,
                    result=r.result,
                    created_at=r.created_at,
                    decisions=[
                        ApprovalDecisionResponse(
                            request_id=d.request_id,
                            decider_user_id=d.decider_user_id,
                            decision=cast(ApprovalDecisionValue, d.decision),
                            comment=d.comment,
                            decided_at=d.decided_at,
                        )
                        for d in r_decs
                    ],
                )
            )
        return out

    async def _get_policy(self, group_id: uuid.UUID, action: str) -> tuple[int, list[str]]:
        policy = (
            await self.session.execute(
                select(ApprovalPolicy).where(
                    ApprovalPolicy.group_id == group_id,
                    ApprovalPolicy.action == action,
                )
            )
        ).scalar_one_or_none()
        if policy is None:
            return DEFAULT_REQUIRED_COUNT, list(DEFAULT_APPROVER_ROLES)
        return policy.required_count, list(policy.approver_roles)

    async def create_request(
        self,
        *,
        group_id: uuid.UUID,
        action: str,
        subject_type: str,
        subject_id: uuid.UUID,
        payload: dict[str, Any],
        requested_by: uuid.UUID,
        actor_role: str | None = None,
        reason: str | None = None,
        ttl_days: int = DEFAULT_TTL_DAYS,
    ) -> ApprovalRequestResponse:
        """Create a pending approval request if one does not already exist for this subject."""
        now = self.clock.now()
        existing = (
            await self.session.execute(
                select(ApprovalRequest.id).where(
                    ApprovalRequest.group_id == group_id,
                    ApprovalRequest.action == action,
                    ApprovalRequest.subject_type == subject_type,
                    ApprovalRequest.subject_id == subject_id,
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.expires_at > now,
                )
            )
        ).first()
        if existing is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                message="A pending approval request already exists for this subject.",
            )

        required_count, _ = await self._get_policy(group_id, action)
        req_row = ApprovalRequest(
            id=uuid.uuid4(),
            group_id=group_id,
            action=action,
            subject_type=subject_type,
            subject_id=subject_id,
            payload=payload,
            payload_hash=compute_payload_hash(payload),
            requested_by=requested_by,
            status="pending",
            required_count=required_count,
            reason=reason,
            expires_at=now + timedelta(days=ttl_days),
            created_at=now,
        )
        self.session.add(req_row)
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="approval.requested",
                entity_type="approval_request",
                entity_id=req_row.id,
                group_id=group_id,
                actor_user_id=requested_by,
                actor_role=actor_role,
                after={
                    "approval_action": action,
                    "subject_type": subject_type,
                    "subject_id": str(subject_id),
                    "required_count": required_count,
                },
            )
        return (await self._build_responses([req_row]))[0]

    async def get_approval(
        self, request_id: uuid.UUID, user: CurrentUser
    ) -> ApprovalRequestResponse:
        approval = (
            await self.session.execute(
                select(ApprovalRequest).where(ApprovalRequest.id == request_id)
            )
        ).scalar_one_or_none()
        if approval is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(approval.group_id, user, self.session)
        _, approver_roles = await self._get_policy(approval.group_id, approval.action)
        allowed = _FULL_READ_ROLES | set(approver_roles)
        if ctx.role not in allowed and approval.requested_by != user.user_id:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        return (await self._build_responses([approval]))[0]

    async def list_group_approvals(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        status_filter: str | None = None,
        action_filter: str | None = None,
    ) -> Page[ApprovalRequestResponse]:
        ctx = await require_member(group_id, user, self.session)
        stmt = select(ApprovalRequest).where(ApprovalRequest.group_id == group_id)
        if ctx.role not in _FULL_READ_ROLES:
            stmt = stmt.where(ApprovalRequest.requested_by == user.user_id)
        if status_filter is not None:
            stmt = stmt.where(ApprovalRequest.status == status_filter)
        if action_filter is not None:
            stmt = stmt.where(ApprovalRequest.action == action_filter)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    ApprovalRequest.created_at < c_created,
                    and_(ApprovalRequest.created_at == c_created, ApprovalRequest.id < c_id),
                )
            )
        stmt = stmt.order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc()).limit(
            page.limit + 1
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        items = await self._build_responses(rows)
        return build_page(items, page.limit, lambda r: (r.created_at.isoformat(), str(r.id)))

    async def list_my_approvals(
        self,
        user: CurrentUser,
        *,
        page: PageParams,
        status_filter: str | None = "pending",
    ) -> Page[ApprovalRequestResponse]:
        memberships = list(
            (
                await self.session.execute(
                    select(Membership).where(
                        Membership.user_id == user.user_id,
                        Membership.status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )
        if not memberships:
            return build_page([], page.limit, lambda r: (r.created_at.isoformat(), str(r.id)))

        role_by_group = {m.group_id: m.role for m in memberships}
        group_ids = list(role_by_group.keys())
        policies = list(
            (
                await self.session.execute(
                    select(ApprovalPolicy).where(ApprovalPolicy.group_id.in_(group_ids))
                )
            )
            .scalars()
            .all()
        )
        policy_roles: dict[tuple[uuid.UUID, str], list[str]] = {
            (p.group_id, p.action): list(p.approver_roles) for p in policies
        }

        stmt = select(ApprovalRequest).where(ApprovalRequest.group_id.in_(group_ids))
        if status_filter is not None:
            stmt = stmt.where(ApprovalRequest.status == status_filter)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    ApprovalRequest.created_at < c_created,
                    and_(ApprovalRequest.created_at == c_created, ApprovalRequest.id < c_id),
                )
            )
        stmt = stmt.order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
        all_rows = list((await self.session.execute(stmt)).scalars().all())

        eligible: list[ApprovalRequest] = []
        for req_row in all_rows:
            role = role_by_group.get(req_row.group_id)
            allowed_roles = policy_roles.get(
                (req_row.group_id, req_row.action), DEFAULT_APPROVER_ROLES
            )
            if (role in allowed_roles and req_row.requested_by != user.user_id) or (
                req_row.requested_by == user.user_id
            ):
                eligible.append(req_row)
                if len(eligible) >= page.limit + 1:
                    break

        items = await self._build_responses(eligible)
        return build_page(items, page.limit, lambda r: (r.created_at.isoformat(), str(r.id)))

    async def decide(
        self,
        request_id: uuid.UUID,
        user: CurrentUser,
        req: ApprovalDecideRequest,
    ) -> ApprovalRequestResponse:
        approval = (
            await self.session.execute(
                select(ApprovalRequest).where(ApprovalRequest.id == request_id).with_for_update()
            )
        ).scalar_one_or_none()
        if approval is None:
            raise AppError(ErrorCode.NOT_FOUND)

        if approval.status != "pending":
            raise AppError(ErrorCode.APPROVAL_NOT_PENDING)

        now = self.clock.now()
        if approval.expires_at <= now:
            approval.status = "expired"
            await self.session.flush()
            raise AppError(
                ErrorCode.APPROVAL_NOT_PENDING,
                message="Approval request has expired.",
            )

        _, approver_roles = await self._get_policy(approval.group_id, approval.action)
        ctx = await require_role(
            approval.group_id,
            set(approver_roles),
            user,
            self.session,
            active_only=True,
        )

        if approval.requested_by == user.user_id:
            raise AppError(ErrorCode.SELF_APPROVAL_NOT_ALLOWED)

        if compute_payload_hash(approval.payload) != approval.payload_hash:
            raise AppError(
                ErrorCode.CONFLICT,
                message="Approval request payload integrity check failed.",
            )

        existing_dec = (
            await self.session.execute(
                select(ApprovalDecision).where(
                    ApprovalDecision.request_id == approval.id,
                    ApprovalDecision.decider_user_id == user.user_id,
                )
            )
        ).scalar_one_or_none()
        if existing_dec is not None:
            raise AppError(
                ErrorCode.CONFLICT,
                message="You have already submitted a decision for this request.",
            )

        dec = ApprovalDecision(
            request_id=approval.id,
            decider_user_id=user.user_id,
            decision=req.decision,
            comment=req.comment,
            decided_at=now,
        )
        self.session.add(dec)
        await self.session.flush()

        if req.decision == "reject":
            approval.status = "rejected"
            await self.session.flush()
            if self.audit:
                await self.audit.log(
                    action="approval.rejected",
                    entity_type="approval_request",
                    entity_id=approval.id,
                    group_id=approval.group_id,
                    actor_user_id=user.user_id,
                    actor_role=ctx.role,
                    after={"approval_action": approval.action, "comment": req.comment},
                )
            return (await self._build_responses([approval]))[0]

        approve_count = len(
            (
                await self.session.execute(
                    select(ApprovalDecision.decider_user_id).where(
                        ApprovalDecision.request_id == approval.id,
                        ApprovalDecision.decision == "approve",
                    )
                )
            ).all()
        )
        if approve_count >= approval.required_count:
            handler = get_handler(approval.action)
            if handler is not None:
                await handler.validate(self.session, approval)
                exec_result = await handler.execute(
                    self.session, approval, user.user_id, self.clock, self.audit
                )
            else:
                exec_result = {"status": "approved", "executed": False}
            approval.status = "approved"
            approval.executed_at = now
            approval.result = exec_result
            await self.session.flush()
            if self.audit:
                await self.audit.log(
                    action="approval.executed",
                    entity_type="approval_request",
                    entity_id=approval.id,
                    group_id=approval.group_id,
                    actor_user_id=user.user_id,
                    actor_role=ctx.role,
                    after={"approval_action": approval.action, "result": exec_result},
                )

        return (await self._build_responses([approval]))[0]

    async def cancel(self, request_id: uuid.UUID, user: CurrentUser) -> ApprovalRequestResponse:
        approval = (
            await self.session.execute(
                select(ApprovalRequest).where(ApprovalRequest.id == request_id).with_for_update()
            )
        ).scalar_one_or_none()
        if approval is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(approval.group_id, user, self.session)
        if approval.requested_by != user.user_id:
            check_roles(ctx, {"owner", "treasurer"})
        if approval.status != "pending":
            raise AppError(ErrorCode.APPROVAL_NOT_PENDING)

        approval.status = "cancelled"
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="approval.cancelled",
                entity_type="approval_request",
                entity_id=approval.id,
                group_id=approval.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"approval_action": approval.action},
            )
        return (await self._build_responses([approval]))[0]


async def expire_pending_approvals(session: AsyncSession, clock: Clock) -> int:
    """Batch job helper: mark expired pending approval requests as ``expired``."""
    now = clock.now()
    result = await session.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.status == "pending",
            ApprovalRequest.expires_at <= now,
        )
        .values(status="expired")
    )
    await session.flush()
    rowcount = getattr(result, "rowcount", 0)
    return int(rowcount or 0)

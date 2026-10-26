"""Service layer for Memberships module B04 (D03 B04, D06 §4)."""

from __future__ import annotations

import secrets
import string
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser
from app.core.errors import AppError, ErrorCode
from app.models.group import Group
from app.models.membership import Invitation, JoinRequest, Membership
from app.modules.memberships.schemas import (
    FinancialSummaryResponse,
    InvitationCreateRequest,
    InvitationPreviewResponse,
    InvitationResponse,
    JoinRequestResponse,
    MemberRegisterRequest,
    MemberReplaceRequest,
    MemberResponse,
    MemberUpdateRequest,
)

# Unambiguous alphabet: no 0/O, 1/I/l
_INVITATION_CHARS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _generate_invitation_code() -> str:
    return "".join(secrets.choice(_INVITATION_CHARS) for _ in range(10))


class MembershipService:
    def __init__(self, session: AsyncSession, audit: AuditService | None = None) -> None:
        self.session = session
        self.audit = audit

    def _mask_phone(self, phone: str | None, caller_role: str, is_own: bool) -> str | None:
        if is_own or caller_role in ("owner", "treasurer", "secretary", "auditor"):
            return phone
        return None

    def _to_member_response(
        self, m: Membership, caller_role: str, caller_user_id: uuid.UUID | None = None
    ) -> MemberResponse:
        is_own = caller_user_id is not None and m.user_id == caller_user_id
        return MemberResponse(
            id=m.id,
            group_id=m.group_id,
            user_id=m.user_id,
            member_no=m.member_no,
            display_name=m.display_name,
            phone=self._mask_phone(m.phone, caller_role, is_own),
            role=m.role,  # type: ignore[arg-type]
            status=m.status,  # type: ignore[arg-type]
            payout_position=m.payout_position,
            joined_at=m.joined_at,
            version=m.version,
            created_at=m.created_at,
        )

    async def list_members(
        self,
        group_id: uuid.UUID,
        caller_role: str,
        caller_user_id: uuid.UUID,
        status: str | None = None,
        role: str | None = None,
        q: str | None = None,
    ) -> list[MemberResponse]:
        query = select(Membership).where(Membership.group_id == group_id)
        if status:
            query = query.where(Membership.status == status)
        if role:
            query = query.where(Membership.role == role)
        if q:
            query = query.where(Membership.display_name.ilike(f"%{q}%"))

        query = query.order_by(Membership.member_no.asc())
        result = await self.session.execute(query)
        members = result.scalars().all()

        return [self._to_member_response(m, caller_role, caller_user_id) for m in members]

    async def register_member(
        self,
        user: CurrentUser,
        group_id: uuid.UUID,
        req: MemberRegisterRequest,
    ) -> MemberResponse:
        g_res = await self.session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = g_res.scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        # Check member limit (excluding removed and left)
        count_res = await self.session.execute(
            select(func.count(Membership.id)).where(
                Membership.group_id == group_id,
                Membership.status.notin_(("removed", "left")),
            )
        )
        current_count = count_res.scalar() or 0
        if current_count >= group.rounds_total:
            raise AppError(ErrorCode.MEMBER_LIMIT_REACHED)

        # Get next member_no
        max_no_res = await self.session.execute(
            select(func.coalesce(func.max(Membership.member_no), 0)).where(
                Membership.group_id == group_id
            )
        )
        next_member_no = (max_no_res.scalar() or 0) + 1

        now = datetime.now(UTC)
        member = Membership(
            id=uuid.uuid4(),
            group_id=group_id,
            user_id=None,
            member_no=next_member_no,
            display_name=req.display_name,
            phone=req.phone,
            role=req.role,
            status="active" if group.status == "active" else "pending",
            invited_by=user.user_id,
            joined_at=now,
            version=1,
            created_at=now,
        )
        self.session.add(member)

        if self.audit:
            await self.audit.log(
                action="member.register",
                entity_type="membership",
                entity_id=member.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                after={"display_name": member.display_name, "member_no": member.member_no},
            )

        await self.session.flush()
        return self._to_member_response(member, caller_role="owner", caller_user_id=user.user_id)

    async def get_member(
        self, member_id: uuid.UUID, caller_role: str, caller_user_id: uuid.UUID
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        m = res.scalar_one_or_none()
        if m is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return self._to_member_response(m, caller_role, caller_user_id)

    async def update_member(
        self,
        user: CurrentUser,
        member_id: uuid.UUID,
        req: MemberUpdateRequest,
        caller_role: str,
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        member = res.scalar_one_or_none()
        if member is None:
            raise AppError(ErrorCode.NOT_FOUND)

        if member.version != req.version:
            raise AppError(ErrorCode.CONFLICT)

        if req.role is not None and req.role != member.role:
            if caller_role != "owner":
                raise AppError(ErrorCode.AUTH_FORBIDDEN, message="Only owners can change roles")

            # Last-owner protection
            if member.role == "owner":
                owners_count = await self.session.execute(
                    select(func.count(Membership.id)).where(
                        Membership.group_id == member.group_id,
                        Membership.role == "owner",
                        Membership.status == "active",
                        Membership.id != member.id,
                    )
                )
                if (owners_count.scalar() or 0) == 0:
                    raise AppError(
                        ErrorCode.RULE_VIOLATION,
                        message="Cannot change role of the last active owner",
                    )

            member.role = req.role

        if req.display_name is not None:
            member.display_name = req.display_name
        if req.phone is not None:
            member.phone = req.phone

        member.version += 1
        member.updated_at = datetime.now(UTC)

        if self.audit:
            await self.audit.log(
                action="member.update",
                entity_type="membership",
                entity_id=member.id,
                group_id=member.group_id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        return self._to_member_response(member, caller_role, user.user_id)

    async def get_financial_summary(
        self, member_id: uuid.UUID
    ) -> FinancialSummaryResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        m = res.scalar_one_or_none()
        if m is None:
            raise AppError(ErrorCode.NOT_FOUND)

        return FinancialSummaryResponse(
            member_id=m.id,
            display_name=m.display_name,
            member_no=m.member_no,
            role=m.role,
            status=m.status,
            payout_position=m.payout_position,
            total_contributions="0.00",
            total_penalties="0.00",
            outstanding_balance="0.00",
            missed_payments_count=0,
        )

    async def suspend_member(
        self, user: CurrentUser, member_id: uuid.UUID
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        m = res.scalar_one_or_none()
        if m is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if m.status != "active":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        m.status = "suspended"
        m.version += 1

        if self.audit:
            await self.audit.log(
                action="member.suspend",
                entity_type="membership",
                entity_id=m.id,
                group_id=m.group_id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        return self._to_member_response(m, caller_role="owner", caller_user_id=user.user_id)

    async def reinstate_member(
        self, user: CurrentUser, member_id: uuid.UUID
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        m = res.scalar_one_or_none()
        if m is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if m.status != "suspended":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        m.status = "active"
        m.version += 1

        if self.audit:
            await self.audit.log(
                action="member.reinstate",
                entity_type="membership",
                entity_id=m.id,
                group_id=m.group_id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        return self._to_member_response(m, caller_role="owner", caller_user_id=user.user_id)

    async def remove_member(
        self, user: CurrentUser, member_id: uuid.UUID
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        m = res.scalar_one_or_none()
        if m is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if m.status in ("removed", "left"):
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        m.status = "removed"
        m.left_at = datetime.now(UTC)
        m.version += 1

        if self.audit:
            await self.audit.log(
                action="member.remove",
                entity_type="membership",
                entity_id=m.id,
                group_id=m.group_id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        return self._to_member_response(m, caller_role="owner", caller_user_id=user.user_id)

    async def replace_member(
        self, user: CurrentUser, member_id: uuid.UUID, req: MemberReplaceRequest
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Membership).where(Membership.id == member_id)
        )
        old_m = res.scalar_one_or_none()
        if old_m is None:
            raise AppError(ErrorCode.NOT_FOUND)

        now = datetime.now(UTC)
        # Mark old member left
        old_m.status = "left"
        old_m.left_at = now
        old_payout_pos = old_m.payout_position
        old_m.payout_position = None

        # Allocate new membership
        max_no_res = await self.session.execute(
            select(func.coalesce(func.max(Membership.member_no), 0)).where(
                Membership.group_id == old_m.group_id
            )
        )
        new_no = (max_no_res.scalar() or 0) + 1

        new_m = Membership(
            id=uuid.uuid4(),
            group_id=old_m.group_id,
            user_id=req.new_user_id,
            member_no=new_no,
            display_name=req.new_display_name,
            phone=req.new_phone,
            role="member",
            status="active",
            payout_position=old_payout_pos,
            joined_at=now,
            version=1,
            created_at=now,
        )
        self.session.add(new_m)

        if self.audit:
            await self.audit.log(
                action="member.replace",
                entity_type="membership",
                entity_id=new_m.id,
                group_id=old_m.group_id,
                actor_user_id=user.user_id,
                after={"replaced_member_id": str(old_m.id), "transfer_arrears": req.transfer_arrears},
            )

        await self.session.flush()
        return self._to_member_response(new_m, caller_role="owner", caller_user_id=user.user_id)

    # --- Invitations ---

    async def create_invitation(
        self, user: CurrentUser, group_id: uuid.UUID, req: InvitationCreateRequest
    ) -> InvitationResponse:
        now = datetime.now(UTC)
        code = _generate_invitation_code()
        expires_at = now + timedelta(days=req.expires_in_days)

        inv = Invitation(
            id=uuid.uuid4(),
            group_id=group_id,
            code=code,
            created_by=user.user_id,
            role_on_join=req.role_on_join,
            membership_id=req.membership_id,
            expires_at=expires_at,
            max_uses=req.max_uses,
            use_count=0,
            created_at=now,
        )
        self.session.add(inv)

        if self.audit:
            await self.audit.log(
                action="invitation.create",
                entity_type="invitation",
                entity_id=inv.id,
                group_id=group_id,
                actor_user_id=user.user_id,
            )

        await self.session.flush()
        return InvitationResponse(
            id=inv.id,
            group_id=inv.group_id,
            code=inv.code,
            role_on_join=inv.role_on_join,
            membership_id=inv.membership_id,
            expires_at=inv.expires_at,
            max_uses=inv.max_uses,
            use_count=inv.use_count,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
        )

    async def list_invitations(self, group_id: uuid.UUID) -> list[InvitationResponse]:
        res = await self.session.execute(
            select(Invitation).where(
                Invitation.group_id == group_id,
                Invitation.revoked_at.is_(None),
            )
        )
        invs = res.scalars().all()
        return [
            InvitationResponse(
                id=inv.id,
                group_id=inv.group_id,
                code=inv.code,
                role_on_join=inv.role_on_join,
                membership_id=inv.membership_id,
                expires_at=inv.expires_at,
                max_uses=inv.max_uses,
                use_count=inv.use_count,
                revoked_at=inv.revoked_at,
                created_at=inv.created_at,
            )
            for inv in invs
        ]

    async def revoke_invitation(self, user: CurrentUser, invitation_id: uuid.UUID) -> None:
        res = await self.session.execute(
            select(Invitation).where(Invitation.id == invitation_id)
        )
        inv = res.scalar_one_or_none()
        if inv is None:
            raise AppError(ErrorCode.NOT_FOUND)

        inv.revoked_at = datetime.now(UTC)
        await self.session.flush()

    async def preview_invitation(self, code: str) -> InvitationPreviewResponse:
        res = await self.session.execute(
            select(Invitation, Group)
            .join(Group, Invitation.group_id == Group.id)
            .where(Invitation.code == code)
        )
        row = res.first()
        if row is None:
            raise AppError(ErrorCode.INVITATION_INVALID)

        inv, group = row
        now = datetime.now(UTC)
        if inv.revoked_at or (inv.expires_at and inv.expires_at < now) or (inv.max_uses and inv.use_count >= inv.max_uses):
            raise AppError(ErrorCode.INVITATION_INVALID)

        count_res = await self.session.execute(
            select(func.count(Membership.id)).where(
                Membership.group_id == group.id,
                Membership.status == "active",
            )
        )
        member_count = count_res.scalar() or 0

        return InvitationPreviewResponse(
            group_id=group.id,
            group_name=group.name,
            member_count=member_count,
            role_on_join=inv.role_on_join,
        )

    async def join_by_invitation(
        self, user: CurrentUser, code: str
    ) -> MemberResponse:
        res = await self.session.execute(
            select(Invitation, Group)
            .join(Group, Invitation.group_id == Group.id)
            .where(Invitation.code == code)
            .with_for_update()
        )
        row = res.first()
        if row is None:
            raise AppError(ErrorCode.INVITATION_INVALID)

        inv, group = row
        now = datetime.now(UTC)
        if inv.revoked_at or (inv.expires_at and inv.expires_at < now) or (inv.max_uses and inv.use_count >= inv.max_uses):
            raise AppError(ErrorCode.INVITATION_INVALID)

        # Check if already a member
        existing_res = await self.session.execute(
            select(Membership).where(
                Membership.group_id == group.id,
                Membership.user_id == user.user_id,
            )
        )
        if existing_res.scalar_one_or_none() is not None:
            raise AppError(ErrorCode.CONFLICT, message="You are already a member of this group")

        # Claim flow: if membership_id is specified on invitation
        if inv.membership_id is not None:
            m_res = await self.session.execute(
                select(Membership).where(Membership.id == inv.membership_id)
            )
            claimed_m = m_res.scalar_one_or_none()
            if claimed_m and claimed_m.user_id is None:
                claimed_m.user_id = user.user_id
                claimed_m.claimed_at = now
                claimed_m.status = "active"
                claimed_m.version += 1
                inv.use_count += 1
                await self.session.flush()
                return self._to_member_response(claimed_m, caller_role=claimed_m.role, caller_user_id=user.user_id)

        # Normal join: create new membership
        count_res = await self.session.execute(
            select(func.count(Membership.id)).where(
                Membership.group_id == group.id,
                Membership.status.notin_(("removed", "left")),
            )
        )
        if (count_res.scalar() or 0) >= group.rounds_total:
            raise AppError(ErrorCode.MEMBER_LIMIT_REACHED)

        max_no_res = await self.session.execute(
            select(func.coalesce(func.max(Membership.member_no), 0)).where(
                Membership.group_id == group.id
            )
        )
        next_no = (max_no_res.scalar() or 0) + 1

        new_member = Membership(
            id=uuid.uuid4(),
            group_id=group.id,
            user_id=user.user_id,
            member_no=next_no,
            display_name=user.display_name,
            phone=user.phone,
            role=inv.role_on_join,
            status="active" if group.status == "active" else "pending",
            invited_by=inv.created_by,
            joined_at=now,
            version=1,
            created_at=now,
        )
        self.session.add(new_member)
        inv.use_count += 1

        await self.session.flush()
        return self._to_member_response(new_member, caller_role=new_member.role, caller_user_id=user.user_id)

    # --- Join Requests ---

    async def list_join_requests(self, group_id: uuid.UUID) -> list[JoinRequestResponse]:
        res = await self.session.execute(
            select(JoinRequest).where(
                JoinRequest.group_id == group_id,
                JoinRequest.status == "pending",
            )
        )
        reqs = res.scalars().all()
        return [
            JoinRequestResponse(
                id=r.id,
                group_id=r.group_id,
                user_id=r.user_id,
                message=r.message,
                status=r.status,
                created_at=r.created_at,
            )
            for r in reqs
        ]

    async def approve_join_request(
        self, user: CurrentUser, request_id: uuid.UUID
    ) -> MemberResponse:
        res = await self.session.execute(
            select(JoinRequest, Group)
            .join(Group, JoinRequest.group_id == Group.id)
            .where(JoinRequest.id == request_id)
        )
        row = res.first()
        if row is None:
            raise AppError(ErrorCode.NOT_FOUND)

        j_req, group = row
        if j_req.status != "pending":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        now = datetime.now(UTC)
        j_req.status = "approved"
        j_req.decided_by = user.user_id
        j_req.decided_at = now

        max_no_res = await self.session.execute(
            select(func.coalesce(func.max(Membership.member_no), 0)).where(
                Membership.group_id == group.id
            )
        )
        next_no = (max_no_res.scalar() or 0) + 1

        member = Membership(
            id=uuid.uuid4(),
            group_id=group.id,
            user_id=j_req.user_id,
            member_no=next_no,
            display_name=f"Member {next_no}",
            role="member",
            status="active" if group.status == "active" else "pending",
            joined_at=now,
            version=1,
            created_at=now,
        )
        self.session.add(member)

        await self.session.flush()
        return self._to_member_response(member, caller_role="owner", caller_user_id=user.user_id)

    async def reject_join_request(
        self, user: CurrentUser, request_id: uuid.UUID
    ) -> None:
        res = await self.session.execute(
            select(JoinRequest).where(JoinRequest.id == request_id)
        )
        j_req = res.scalar_one_or_none()
        if j_req is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if j_req.status != "pending":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        j_req.status = "rejected"
        j_req.decided_by = user.user_id
        j_req.decided_at = datetime.now(UTC)
        await self.session.flush()

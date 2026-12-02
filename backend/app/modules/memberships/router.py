"""API router for Memberships, Invitations, and Join Requests (D03 B04)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select

from app.core.audit import AuditService
from app.core.auth import (
    AuthUser,
    check_roles,
    require_member,
)
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.core.idempotency import IdempotencyDep
from app.models.approval import ApprovalPolicy
from app.models.membership import Invitation, JoinRequest, Membership
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.memberships.schemas import (
    FinancialSummaryResponse,
    InvitationCreateRequest,
    InvitationPreviewResponse,
    InvitationResponse,
    JoinRequestCreate,
    JoinRequestRejectRequest,
    JoinRequestResponse,
    MemberRegisterRequest,
    MemberRemoveRequest,
    MemberReplaceRequest,
    MemberResponse,
    MemberUpdateRequest,
)
from app.modules.memberships.service import MembershipService

router = APIRouter(tags=["memberships"])


def get_membership_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> MembershipService:
    audit = AuditService(session, request)
    return MembershipService(session, audit, clock=clock)


async def _get_membership_row(member_id: uuid.UUID, session: DbSession) -> Membership:
    res = await session.execute(select(Membership).where(Membership.id == member_id))
    m = res.scalar_one_or_none()
    if m is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return m


async def _get_invitation_group_id(invitation_id: uuid.UUID, session: DbSession) -> uuid.UUID:
    res = await session.execute(select(Invitation.group_id).where(Invitation.id == invitation_id))
    gid = res.scalar_one_or_none()
    if gid is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return gid


async def _get_join_request_group_id(request_id: uuid.UUID, session: DbSession) -> uuid.UUID:
    res = await session.execute(select(JoinRequest.group_id).where(JoinRequest.id == request_id))
    gid = res.scalar_one_or_none()
    if gid is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return gid


# --- Group scoped member endpoints ---


@router.get("/groups/{id}/members", response_model=list[MemberResponse])
async def list_group_members(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
    status: str | None = None,
    role: str | None = None,
    q: str | None = None,
) -> list[MemberResponse]:
    """List members of a group."""
    ctx = await require_member(id, user, session)
    return await service.list_members(
        id, caller_role=ctx.role, caller_user_id=user.user_id, status=status, role=role, q=q
    )


@router.post("/groups/{id}/members", response_model=MemberResponse)
async def register_member(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    req: MemberRegisterRequest,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse | Response:
    """Register a new member (Owner or Secretary only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    ctx = await require_member(id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    res = await service.register_member(user, id, req)
    await idem.save(res)
    return res


# --- Individual member endpoints ---


@router.get("/members/{id}", response_model=MemberResponse)
async def get_member(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Get member details."""
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    return await service.get_member(id, caller_role=ctx.role, caller_user_id=user.user_id)


@router.patch("/members/{id}", response_model=MemberResponse)
async def update_member(
    id: uuid.UUID,
    user: AuthUser,
    req: MemberUpdateRequest,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Update member details (O or S; role change: O only)."""
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    return await service.update_member(user, id, req, caller_role=ctx.role)


@router.get("/members/{id}/financial-summary", response_model=FinancialSummaryResponse)
async def get_financial_summary(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> FinancialSummaryResponse:
    """Get member financial summary (Own for member, any for officers/auditors)."""
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    if ctx.role == "member" and m.user_id != user.user_id:
        raise AppError(ErrorCode.AUTH_FORBIDDEN)
    return await service.get_financial_summary(id)


@router.post("/members/{id}/suspend", response_model=MemberResponse)
async def suspend_member(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Suspend a member (Owner only)."""
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})
    return await service.suspend_member(user, id)


@router.post("/members/{id}/reinstate", response_model=MemberResponse)
async def reinstate_member(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Reinstate a suspended member (Owner only)."""
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})
    return await service.reinstate_member(user, id)


@router.post("/members/{id}/remove", response_model=MemberResponse | ApprovalRequestResponse)
async def remove_member(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
    req: MemberRemoveRequest | None = None,
) -> MemberResponse | ApprovalRequestResponse | Response:
    """Remove a member (Owner only; delegates to B11 if policy requires >1 approvals) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})

    policy = (
        await session.execute(
            select(ApprovalPolicy).where(
                ApprovalPolicy.group_id == m.group_id,
                ApprovalPolicy.action == "member_remove",
            )
        )
    ).scalar_one_or_none()
    if (req and req.require_approval) or (policy is not None and policy.required_count > 1):
        register_default_executors()
        approvals = ApprovalService(session, clock, AuditService(session, request))
        approval = await approvals.create_request(
            group_id=m.group_id,
            action="member_remove",
            subject_type="membership",
            subject_id=m.id,
            payload={
                "membership_id": str(m.id),
                "reason": req.reason if req else None,
                "settle_arrears": req.settle_arrears if req else None,
            },
            requested_by=user.user_id,
            actor_role=ctx.role,
            reason=req.reason if req else None,
        )
        await idem.save(approval, status_code=202)
        return approval

    res = await service.remove_member(user, id, req)
    await idem.save(res)
    return res


@router.post("/members/{id}/replace", response_model=MemberResponse)
async def replace_member(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    req: MemberReplaceRequest,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse | Response:
    """Replace an unpaid member with another (Owner only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    m = await _get_membership_row(id, session)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})
    res = await service.replace_member(user, id, req)
    await idem.save(res)
    return res


# --- Invitations ---


@router.post("/groups/{id}/invitations", response_model=InvitationResponse)
async def create_invitation(
    id: uuid.UUID,
    user: AuthUser,
    req: InvitationCreateRequest,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> InvitationResponse:
    """Create group invitation (Owner or Secretary)."""
    ctx = await require_member(id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    return await service.create_invitation(user, id, req)


@router.get("/groups/{id}/invitations", response_model=list[InvitationResponse])
async def list_invitations(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> list[InvitationResponse]:
    """List active invitations (Owner or Secretary)."""
    ctx = await require_member(id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    return await service.list_invitations(id)


@router.delete("/invitations/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> Response:
    """Revoke an invitation (Owner or Secretary)."""
    group_id = await _get_invitation_group_id(id, session)
    ctx = await require_member(group_id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    await service.revoke_invitation(user, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/invitations/{code}", response_model=InvitationPreviewResponse)
async def preview_invitation(
    code: str,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> InvitationPreviewResponse:
    """Preview invitation details before joining."""
    return await service.preview_invitation(code)


@router.post("/invitations/{code}/join", response_model=MemberResponse)
async def join_by_invitation(
    code: str,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> MemberResponse | Response:
    """Join group using an invitation code [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    res = await service.join_by_invitation(user, code)
    await idem.save(res)
    return res


# --- Join Requests ---


@router.post("/groups/{id}/join-requests", response_model=JoinRequestResponse)
async def submit_join_request(
    id: uuid.UUID,
    user: AuthUser,
    req: JoinRequestCreate,
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> JoinRequestResponse:
    """Submit a request to join a group."""
    return await service.create_join_request(user, id, req)


@router.get("/groups/{id}/join-requests", response_model=list[JoinRequestResponse])
async def list_join_requests(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> list[JoinRequestResponse]:
    """List pending join requests (Owner or Secretary)."""
    ctx = await require_member(id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    return await service.list_join_requests(id)


@router.post("/join-requests/{id}/approve", response_model=MemberResponse)
async def approve_join_request(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse | Response:
    """Approve a join request (Owner or Secretary) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    group_id = await _get_join_request_group_id(id, session)
    ctx = await require_member(group_id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    res = await service.approve_join_request(user, id)
    await idem.save(res)
    return res


@router.post("/join-requests/{id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_join_request(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
    req: JoinRequestRejectRequest | None = None,
) -> Response:
    """Reject a join request (Owner or Secretary)."""
    group_id = await _get_join_request_group_id(id, session)
    ctx = await require_member(group_id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    await service.reject_join_request(user, id, comment=req.comment if req else None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

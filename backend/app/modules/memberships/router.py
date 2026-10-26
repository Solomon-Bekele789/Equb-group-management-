"""API router for Memberships, Invitations, and Join Requests (D03 B04)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.core.audit import AuditService
from app.core.auth import (
    AuthUser,
    CurrentUser,
    check_roles,
    require_member,
)
from app.core.database import DbSession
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
from app.modules.memberships.service import MembershipService

router = APIRouter(tags=["memberships"])


def get_membership_service(session: DbSession, request: Request) -> MembershipService:
    audit = AuditService(session, request)
    return MembershipService(session, audit)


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
    req: MemberRegisterRequest,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Register a new member (Owner or Secretary only)."""
    ctx = await require_member(id, user, session)
    check_roles(ctx, {"owner", "secretary"})
    return await service.register_member(user, id, req)


# --- Individual member endpoints ---


@router.get("/members/{id}", response_model=MemberResponse)
async def get_member(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Get member details."""
    res = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
    ctx = await require_member(res.group_id, user, session)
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
    m = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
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
    m = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
    ctx = await require_member(m.group_id, user, session)
    if ctx.role == "member" and m.user_id != user.user_id:
        from app.core.errors import AppError, ErrorCode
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
    m = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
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
    m = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})
    return await service.reinstate_member(user, id)


@router.post("/members/{id}/remove", response_model=MemberResponse)
async def remove_member(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Remove a member (Owner only)."""
    m = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})
    return await service.remove_member(user, id)


@router.post("/members/{id}/replace", response_model=MemberResponse)
async def replace_member(
    id: uuid.UUID,
    user: AuthUser,
    req: MemberReplaceRequest,
    service: Annotated[MembershipService, Depends(get_membership_service)],
    session: DbSession,
) -> MemberResponse:
    """Replace an unpaid member with another (Owner only)."""
    m = await service.get_member(id, caller_role="auditor", caller_user_id=user.user_id)
    ctx = await require_member(m.group_id, user, session)
    check_roles(ctx, {"owner"})
    return await service.replace_member(user, id, req)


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
) -> Response:
    """Revoke an invitation."""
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
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> MemberResponse:
    """Join group using an invitation code."""
    return await service.join_by_invitation(user, code)


# --- Join Requests ---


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
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> MemberResponse:
    """Approve a join request (Owner or Secretary)."""
    return await service.approve_join_request(user, id)


@router.post("/join-requests/{id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_join_request(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[MembershipService, Depends(get_membership_service)],
) -> Response:
    """Reject a join request (Owner or Secretary)."""
    await service.reject_join_request(user, id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""API router for Groups, Settings, Payout Order & Draws modules B03 & B05 (D03 B03, B05)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.audit import AuditService
from app.core.auth import (
    AuthUser,
    MemberContext,
    check_roles,
    require_member,
)
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.idempotency import IdempotencyDep
from app.modules.groups.schemas import (
    ApprovalPoliciesResponse,
    ApprovalPoliciesUpdateRequest,
    DrawResponse,
    GroupCreateRequest,
    GroupResponse,
    GroupSettingsResponse,
    GroupSettingsUpdateRequest,
    GroupUpdateRequest,
    PayoutOrderResponse,
    PayoutOrderUpdateRequest,
)
from app.modules.groups.service import GroupService

router = APIRouter(prefix="/groups", tags=["groups"])


def get_group_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> GroupService:
    audit = AuditService(session, request)
    return GroupService(session, audit, clock=clock)


async def _require_owner(
    group_id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
) -> MemberContext:
    ctx = await require_member(group_id, user, session)
    check_roles(ctx, {"owner"})
    return ctx


async def _require_group_reader(
    group_id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
) -> MemberContext:
    return await require_member(group_id, user, session)


@router.post("", response_model=GroupResponse)
async def create_group(
    user: AuthUser,
    req: GroupCreateRequest,
    service: Annotated[GroupService, Depends(get_group_service)],
) -> GroupResponse:
    """Create a new Equb group with default settings, policies, and owner membership."""
    return await service.create_group(user, req)


@router.get("/{id}", response_model=GroupResponse)
async def get_group(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupResponse:
    """Get group details."""
    await _require_group_reader(id, user, session)
    return await service.get_group(id)


@router.patch("/{id}", response_model=GroupResponse)
async def update_group(
    id: uuid.UUID,
    user: AuthUser,
    req: GroupUpdateRequest,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupResponse:
    """Update group details (Owner only)."""
    await _require_owner(id, user, session)
    return await service.update_group(user, id, req)


@router.get("/{id}/settings", response_model=GroupSettingsResponse)
async def get_group_settings(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupSettingsResponse:
    """Get group settings."""
    await _require_group_reader(id, user, session)
    return await service.get_settings(id)


@router.patch("/{id}/settings", response_model=GroupSettingsResponse)
async def update_group_settings(
    id: uuid.UUID,
    user: AuthUser,
    req: GroupSettingsUpdateRequest,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupSettingsResponse:
    """Update group settings (Owner only, in draft)."""
    await _require_owner(id, user, session)
    return await service.update_settings(user, id, req)


@router.post("/{id}/activate", response_model=GroupResponse)
async def activate_group(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupResponse | Response:
    """Activate group after verifying all preconditions (Owner only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    await _require_owner(id, user, session)
    res = await service.activate_group(user, id)
    await idem.save(res)
    return res


@router.post("/{id}/suspend", response_model=GroupResponse)
async def suspend_group(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupResponse:
    """Suspend an active group (Owner only)."""
    await _require_owner(id, user, session)
    return await service.suspend_group(user, id)


@router.post("/{id}/resume", response_model=GroupResponse)
async def resume_group(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupResponse:
    """Resume a suspended group (Owner only)."""
    await _require_owner(id, user, session)
    return await service.resume_group(user, id)


@router.post("/{id}/archive", response_model=GroupResponse)
async def archive_group(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> GroupResponse | Response:
    """Archive a draft or completed group (Owner only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    await _require_owner(id, user, session)
    res = await service.archive_group(user, id)
    await idem.save(res)
    return res


@router.get("/{id}/approval-policies", response_model=ApprovalPoliciesResponse)
async def get_approval_policies(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> ApprovalPoliciesResponse:
    """List approval policies for a group."""
    await _require_group_reader(id, user, session)
    return await service.get_approval_policies(id)


@router.put("/{id}/approval-policies", response_model=ApprovalPoliciesResponse)
async def update_approval_policies(
    id: uuid.UUID,
    user: AuthUser,
    req: ApprovalPoliciesUpdateRequest,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> ApprovalPoliciesResponse:
    """Update approval policies (Owner only, in draft)."""
    await _require_owner(id, user, session)
    return await service.update_approval_policies(user, id, req)


@router.get("/{id}/payout-order", response_model=PayoutOrderResponse)
async def get_payout_order(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> PayoutOrderResponse:
    """Get the payout rotation order of members."""
    ctx = await _require_group_reader(id, user, session)
    return await service.get_payout_order(id, ctx)


@router.put("/{id}/payout-order", response_model=PayoutOrderResponse)
async def set_payout_order(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    req: PayoutOrderUpdateRequest,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> PayoutOrderResponse | Response:
    """Set the fixed rotation payout order (Owner only, in draft) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    await _require_owner(id, user, session)
    res = await service.set_payout_order(id, user, req)
    await idem.save(res)
    return res


@router.post("/{id}/draw", response_model=DrawResponse)
async def execute_draw(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> DrawResponse | Response:
    """Execute random draw for payout order (Owner only, in draft) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    await _require_owner(id, user, session)
    res = await service.execute_draw(id, user)
    await idem.save(res)
    return res


@router.get("/{id}/draw", response_model=DrawResponse)
async def get_draw(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[GroupService, Depends(get_group_service)],
    session: DbSession,
) -> DrawResponse:
    """Get the executed draw result."""
    await _require_group_reader(id, user, session)
    return await service.get_draw(id)

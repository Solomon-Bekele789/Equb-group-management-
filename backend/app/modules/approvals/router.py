"""API router for Approvals module B11 (D03 B11)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.idempotency import IdempotencyDep
from app.core.pagination import Page, PageParamsDep
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalDecideRequest, ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService

router = APIRouter(tags=["approvals"])
register_default_executors()


def get_approval_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ApprovalService:
    register_default_executors()
    audit = AuditService(session, request)
    return ApprovalService(session, clock, audit)


ApprovalServiceDep = Annotated[ApprovalService, Depends(get_approval_service)]


@router.get("/approvals", response_model=Page[ApprovalRequestResponse])
async def list_my_approvals(
    user: AuthUser,
    page: PageParamsDep,
    service: ApprovalServiceDep,
    status: str | None = "pending",
) -> Page[ApprovalRequestResponse]:
    """List approval requests awaiting the caller's decision across groups."""
    return await service.list_my_approvals(user, page=page, status_filter=status)


@router.get("/groups/{group_id}/approvals", response_model=Page[ApprovalRequestResponse])
async def list_group_approvals(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: ApprovalServiceDep,
    status: str | None = None,
    action: str | None = None,
) -> Page[ApprovalRequestResponse]:
    """List approval requests for a group."""
    return await service.list_group_approvals(
        group_id,
        user,
        page=page,
        status_filter=status,
        action_filter=action,
    )


@router.get("/approvals/{request_id}", response_model=ApprovalRequestResponse)
async def get_approval(
    request_id: uuid.UUID,
    user: AuthUser,
    service: ApprovalServiceDep,
) -> ApprovalRequestResponse:
    """Get approval request details and recorded decisions."""
    return await service.get_approval(request_id, user)


@router.post("/approvals/{request_id}/decide", response_model=ApprovalRequestResponse)
async def decide_approval(
    request_id: uuid.UUID,
    req: ApprovalDecideRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: ApprovalServiceDep,
) -> ApprovalRequestResponse:
    """Record an approve/reject decision and execute atomically on quorum [idem]."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    res = await service.decide(request_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res


@router.post("/approvals/{request_id}/cancel", response_model=ApprovalRequestResponse)
async def cancel_approval(
    request_id: uuid.UUID,
    user: AuthUser,
    service: ApprovalServiceDep,
) -> ApprovalRequestResponse:
    """Cancel a pending approval request."""
    return await service.cancel(request_id, user)

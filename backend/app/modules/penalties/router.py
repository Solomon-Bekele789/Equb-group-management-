"""API router for Penalties module B08 (D03 B08)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.idempotency import IdempotencyDep
from app.core.pagination import Page, PageParamsDep
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.penalties.schemas import PenaltyResponse, PenaltyWaiveRequest
from app.modules.penalties.service import PenaltyService

router = APIRouter(tags=["penalties"])


def get_penalty_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> PenaltyService:
    audit = AuditService(session, request)
    approvals = ApprovalService(session, clock, audit)
    return PenaltyService(session, clock, approvals, audit)


PenaltyServiceDep = Annotated[PenaltyService, Depends(get_penalty_service)]


@router.get("/groups/{group_id}/penalties", response_model=Page[PenaltyResponse])
async def list_group_penalties(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: PenaltyServiceDep,
    status: str | None = None,
) -> Page[PenaltyResponse]:
    """List penalties for a group (members see only their own)."""
    return await service.list_group_penalties(group_id, user, page=page, status_filter=status)


@router.get("/obligations/{obligation_id}/penalties", response_model=list[PenaltyResponse])
async def list_obligation_penalties(
    obligation_id: uuid.UUID,
    user: AuthUser,
    service: PenaltyServiceDep,
) -> list[PenaltyResponse]:
    """List penalties attached to an obligation."""
    return await service.list_obligation_penalties(obligation_id, user)


@router.post(
    "/penalties/{penalty_id}/waive",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def waive_penalty(
    penalty_id: uuid.UUID,
    req: PenaltyWaiveRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PenaltyServiceDep,
) -> ApprovalRequestResponse:
    """Create a multi-sig approval request to waive an unpaid penalty (D03 B08)."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    res = await service.request_waive(penalty_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=202)
    return res

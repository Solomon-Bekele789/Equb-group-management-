"""API router for Polls, Votes & Rule Changes module B14 (D03 B14)."""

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
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.governance.schemas import (
    PollCreateRequest,
    PollResponse,
    PollResultResponse,
    RuleChangeCreateRequest,
    RuleChangeResponse,
    VoteCastRequest,
    VoteResponse,
)
from app.modules.governance.service import GovernanceService

router = APIRouter(tags=["governance"])


def get_governance_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> GovernanceService:
    register_default_executors()
    audit = AuditService(session, request)
    approvals = ApprovalService(session, clock, audit)
    return GovernanceService(session, clock, approvals, audit)


GovernanceServiceDep = Annotated[GovernanceService, Depends(get_governance_service)]


@router.get("/groups/{group_id}/polls", response_model=Page[PollResponse])
async def list_polls(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: GovernanceServiceDep,
) -> Page[PollResponse]:
    """List polls and proposals for a group."""
    return await service.list_polls(group_id, user, page=page)


@router.post(
    "/groups/{group_id}/polls",
    response_model=PollResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_poll(
    group_id: uuid.UUID,
    req: PollCreateRequest,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> PollResponse:
    """Create a poll or rule-change proposal."""
    return await service.create_poll(group_id, user, req)


@router.get("/polls/{poll_id}", response_model=PollResponse)
async def get_poll(
    poll_id: uuid.UUID,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> PollResponse:
    """Get poll details."""
    return await service.get_poll(poll_id, user)


@router.put("/polls/{poll_id}/vote", response_model=VoteResponse)
async def cast_vote(
    poll_id: uuid.UUID,
    req: VoteCastRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: GovernanceServiceDep,
) -> VoteResponse:
    """Cast or change a vote on an open poll/proposal [idem]."""
    if idem.replay_response is not None:
        return VoteResponse.model_validate(idem.replay_response)
    res = await service.cast_vote(poll_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res


@router.post("/polls/{poll_id}/cancel", response_model=PollResponse)
async def cancel_poll(
    poll_id: uuid.UUID,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> PollResponse:
    """Cancel an open poll."""
    return await service.cancel_poll(poll_id, user)


@router.get("/polls/{poll_id}/result", response_model=PollResultResponse)
async def get_poll_result(
    poll_id: uuid.UUID,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> PollResultResponse:
    """Get tally & quorum status for a poll or proposal."""
    return await service.get_poll_result(poll_id, user)


@router.get("/groups/{group_id}/rule-changes", response_model=list[RuleChangeResponse])
async def list_rule_changes(
    group_id: uuid.UUID,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> list[RuleChangeResponse]:
    """List pending and applied rule changes for a group."""
    return await service.list_rule_changes(group_id, user)


@router.post(
    "/groups/{group_id}/rule-changes",
    response_model=RuleChangeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_direct_rule_change(
    group_id: uuid.UUID,
    req: RuleChangeCreateRequest,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> RuleChangeResponse:
    """Create a direct rule change when group voting is not required (Owner only)."""
    return await service.create_direct_rule_change(group_id, user, req)


@router.post(
    "/rule-changes/{rule_change_id}/apply",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def apply_rule_change(
    rule_change_id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: GovernanceServiceDep,
) -> ApprovalRequestResponse:
    """Create approval request to apply a pending rule change to future scheduled rounds [idem]."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    res = await service.request_apply_rule_change(rule_change_id, user)
    await idem.save(res.model_dump(mode="json"), status_code=202)
    return res


@router.post("/rule-changes/{rule_change_id}/cancel", response_model=RuleChangeResponse)
async def cancel_rule_change(
    rule_change_id: uuid.UUID,
    user: AuthUser,
    service: GovernanceServiceDep,
) -> RuleChangeResponse:
    """Cancel a pending rule change."""
    return await service.cancel_rule_change(rule_change_id, user)

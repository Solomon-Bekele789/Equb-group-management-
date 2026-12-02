"""API router for Rounds and Obligations module B06 (D03 B06)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select

from app.core.audit import AuditService
from app.core.auth import (
    AuthUser,
    MemberContext,
    check_roles,
    require_member,
)
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.core.idempotency import IdempotencyDep
from app.models.round import Obligation, Round
from app.modules.rounds.schemas import (
    ObligationResponse,
    RoundCloseRequest,
    RoundResponse,
    RoundScheduleItem,
    RoundUpdateRequest,
)
from app.modules.rounds.service import RoundService

router = APIRouter(tags=["rounds"])


def get_round_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> RoundService:
    audit = AuditService(session, request)
    return RoundService(session, audit, clock=clock)


async def _require_group_member(
    group_id: uuid.UUID, user: AuthUser, session: DbSession
) -> MemberContext:
    return await require_member(group_id=group_id, user=user, session=session)


async def _require_officer(
    group_id: uuid.UUID, user: AuthUser, session: DbSession
) -> MemberContext:
    ctx = await require_member(group_id=group_id, user=user, session=session)
    check_roles(ctx, {"owner", "treasurer"})
    return ctx


async def _get_round_group_id(round_id: uuid.UUID, session: DbSession) -> uuid.UUID:
    res = await session.execute(select(Round.group_id).where(Round.id == round_id))
    group_id = res.scalar_one_or_none()
    if group_id is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Round not found.")
    return group_id


async def _get_obligation_group_id(obligation_id: uuid.UUID, session: DbSession) -> uuid.UUID:
    res = await session.execute(select(Obligation.group_id).where(Obligation.id == obligation_id))
    group_id = res.scalar_one_or_none()
    if group_id is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Obligation not found.")
    return group_id


# --- Group-scoped round endpoints ---


@router.get("/groups/{id}/rounds", response_model=list[RoundResponse])
async def list_rounds(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> list[RoundResponse]:
    """List rounds with summary statistics for a group."""
    await _require_group_member(id, user, session)
    return await service.list_rounds(id)


@router.get("/groups/{id}/schedule", response_model=list[RoundScheduleItem])
async def get_schedule(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> list[RoundScheduleItem]:
    """Get schedule timeline with round dates and recipients."""
    await _require_group_member(id, user, session)
    return await service.get_schedule(id)


@router.post("/groups/{id}/open-due-rounds", response_model=list[RoundResponse])
async def open_due_rounds_for_group(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> list[RoundResponse]:
    """Trigger opening of due rounds for a group (Owner or Treasurer)."""
    await _require_officer(id, user, session)
    return await service.open_due_rounds(group_id=id)


# --- Round-scoped endpoints ---


@router.get("/rounds/{id}", response_model=RoundResponse)
async def get_round(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> RoundResponse:
    """Get round details by ID."""
    group_id = await _get_round_group_id(id, session)
    await _require_group_member(group_id, user, session)
    return await service.get_round(id)


@router.patch("/rounds/{id}", response_model=RoundResponse)
async def update_round(
    id: uuid.UUID,
    user: AuthUser,
    req: RoundUpdateRequest,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> RoundResponse:
    """Edit dates of a scheduled round (Owner only per D03 B06)."""
    group_id = await _get_round_group_id(id, session)
    ctx = await _require_group_member(group_id, user, session)
    check_roles(ctx, {"owner"})
    return await service.update_round(id, user, req)


@router.post("/rounds/{id}/open", response_model=RoundResponse)
async def open_round(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> RoundResponse | Response:
    """Open a scheduled round early (Owner or Treasurer only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    group_id = await _get_round_group_id(id, session)
    await _require_officer(group_id, user, session)
    res = await service.open_round(id, user)
    await idem.save(res)
    return res


@router.post("/rounds/{id}/close", response_model=RoundResponse)
async def close_round(
    id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    req: RoundCloseRequest,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> RoundResponse | Response:
    """Close an open round (Owner or Treasurer only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    group_id = await _get_round_group_id(id, session)
    await _require_officer(group_id, user, session)
    res = await service.close_round(id, user, req)
    await idem.save(res)
    return res


@router.get("/rounds/{id}/obligations", response_model=list[ObligationResponse])
async def list_obligations(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
    state: Annotated[str | None, Query()] = None,
    member_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[ObligationResponse]:
    """List contribution obligations for a round with payment states."""
    group_id = await _get_round_group_id(id, session)
    await _require_group_member(group_id, user, session)
    return await service.list_obligations(id, state=state, member_id=member_id)


# --- Obligation-scoped endpoint ---


@router.get("/obligations/{id}", response_model=ObligationResponse)
async def get_obligation(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[RoundService, Depends(get_round_service)],
    session: DbSession,
) -> ObligationResponse:
    """Get details of a single obligation."""
    group_id = await _get_obligation_group_id(id, session)
    await _require_group_member(group_id, user, session)
    return await service.get_obligation(id)

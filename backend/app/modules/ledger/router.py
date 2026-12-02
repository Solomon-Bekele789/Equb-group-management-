"""API router for Ledger module B10 (D03 B10)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select

from app.core.audit import AuditService
from app.core.auth import AuthUser, require_role
from app.core.clock import Clock, get_clock, today_in
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.core.idempotency import IdempotencyDep
from app.core.money import format_money
from app.core.pagination import Page, PageParamsDep
from app.models.group import Group
from app.models.ledger import LedgerEntry
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.ledger.schemas import (
    CashbookSummaryResponse,
    ChainVerificationResponse,
    LedgerAdjustmentRequest,
    LedgerEntryResponse,
    LedgerReverseRequest,
    OpeningBalanceRequest,
)
from app.modules.ledger.service import LedgerService

router = APIRouter(tags=["ledger"])


def get_ledger_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> LedgerService:
    audit = AuditService(session, request)
    return LedgerService(session, clock, audit)


LedgerServiceDep = Annotated[LedgerService, Depends(get_ledger_service)]


@router.get("/groups/{group_id}/ledger", response_model=Page[LedgerEntryResponse])
async def list_group_ledger(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: LedgerServiceDep,
    type: str | None = None,
    direction: str | None = None,
    method: str | None = None,
    round_id: uuid.UUID | None = None,
    membership_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[LedgerEntryResponse]:
    """List append-only hash-chained ledger entries for a group."""
    return await service.list_entries(
        group_id,
        user,
        page=page,
        entry_type=type,
        direction=direction,
        method=method,
        round_id=round_id,
        membership_id=membership_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/ledger/{entry_id}", response_model=LedgerEntryResponse)
async def get_ledger_entry(
    entry_id: uuid.UUID,
    user: AuthUser,
    service: LedgerServiceDep,
) -> LedgerEntryResponse:
    """Get a single ledger entry."""
    return await service.get_entry(entry_id, user)


@router.get("/groups/{group_id}/cashbook", response_model=CashbookSummaryResponse)
async def get_group_cashbook(
    group_id: uuid.UUID,
    user: AuthUser,
    service: LedgerServiceDep,
) -> CashbookSummaryResponse:
    """Get group cashbook totals and per-method balances."""
    return await service.get_cashbook(group_id, user)


@router.get("/groups/{group_id}/ledger/verify-chain", response_model=ChainVerificationResponse)
async def verify_group_ledger_chain(
    group_id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: LedgerServiceDep,
) -> ChainVerificationResponse:
    """Verify hash chain continuity for a group's ledger."""
    await require_role(group_id, {"owner", "treasurer", "secretary", "auditor"}, user, session)
    return await service.verify_chain(group_id)


@router.post("/groups/{group_id}/ledger/opening-balance", response_model=LedgerEntryResponse)
async def post_opening_balance(
    group_id: uuid.UUID,
    req: OpeningBalanceRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: LedgerServiceDep,
) -> LedgerEntryResponse:
    """Post an initial opening balance entry (Owner only, before transactions)."""
    if idem.replay_response is not None:
        return LedgerEntryResponse.model_validate(idem.replay_response)
    res = await service.post_opening_balance(group_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res


@router.post(
    "/groups/{group_id}/ledger/adjustments",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_ledger_adjustment(
    group_id: uuid.UUID,
    req: LedgerAdjustmentRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ApprovalRequestResponse:
    """Propose a multi-sig ledger adjustment entry [idem]."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    ctx = await require_role(group_id, {"owner", "treasurer"}, user, session, active_only=True)
    group = (await session.execute(select(Group).where(Group.id == group_id))).scalar_one_or_none()
    if group is None:
        raise AppError(ErrorCode.NOT_FOUND)
    occurred = req.occurred_on or today_in(clock, group.timezone)

    register_default_executors()
    approvals = ApprovalService(session, clock, AuditService(session, request))
    approval = await approvals.create_request(
        group_id=group_id,
        action="ledger_adjustment",
        subject_type="group",
        subject_id=group_id,
        payload={
            "direction": req.direction,
            "amount": format_money(req.amount),
            "method": req.method,
            "occurred_on": occurred.isoformat(),
            "reference": req.reference,
            "memo": req.memo,
        },
        requested_by=user.user_id,
        actor_role=ctx.role,
        reason=req.memo,
    )
    await idem.save(approval.model_dump(mode="json"), status_code=202)
    return approval


@router.post(
    "/ledger/{entry_id}/reverse",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reverse_ledger_entry(
    entry_id: uuid.UUID,
    req: LedgerReverseRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ApprovalRequestResponse:
    """Request single-use multi-sig reversal of an individual ledger entry [idem]."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    orig = (
        await session.execute(select(LedgerEntry).where(LedgerEntry.id == entry_id))
    ).scalar_one_or_none()
    if orig is None:
        raise AppError(ErrorCode.NOT_FOUND)
    ctx = await require_role(orig.group_id, {"owner", "treasurer"}, user, session, active_only=True)
    already = (
        await session.execute(
            select(LedgerEntry.id).where(LedgerEntry.reverses_entry_id == entry_id)
        )
    ).first()
    if already is not None:
        raise AppError(
            ErrorCode.CONFLICT,
            message="This ledger entry has already been reversed.",
        )

    register_default_executors()
    approvals = ApprovalService(session, clock, AuditService(session, request))
    approval = await approvals.create_request(
        group_id=orig.group_id,
        action="ledger_adjustment",
        subject_type="ledger_entry",
        subject_id=orig.id,
        payload={
            "reverses_entry_id": str(orig.id),
            "direction": "out" if orig.direction == "in" else "in",
            "amount": format_money(orig.amount),
            "method": orig.method,
            "memo": f"Reversal of #{orig.entry_no}: {req.reason}",
        },
        requested_by=user.user_id,
        actor_role=ctx.role,
        reason=req.reason,
    )
    await idem.save(approval.model_dump(mode="json"), status_code=202)
    return approval

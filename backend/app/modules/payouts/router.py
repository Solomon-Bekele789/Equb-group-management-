"""API router for Payouts module B09 (D03 B09)."""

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
from app.modules.approvals.service import ApprovalService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend
from app.modules.ledger.service import LedgerService
from app.modules.payouts.schemas import (
    PayoutCancelRequest,
    PayoutCompleteRequest,
    PayoutPrepareRequest,
    PayoutPreviewResponse,
    PayoutResponse,
)
from app.modules.payouts.service import PayoutService

router = APIRouter(tags=["payouts"])


def get_payout_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> PayoutService:
    audit = AuditService(session, request)
    storage = get_storage_backend()
    docs = DocumentService(session, storage, clock, audit)
    ledger = LedgerService(session, clock, audit)
    approvals = ApprovalService(session, clock, audit)
    return PayoutService(session, clock, ledger, approvals, docs, audit)


PayoutServiceDep = Annotated[PayoutService, Depends(get_payout_service)]


@router.get("/rounds/{round_id}/payout", response_model=PayoutPreviewResponse)
async def preview_round_payout(
    round_id: uuid.UUID,
    user: AuthUser,
    service: PayoutServiceDep,
) -> PayoutPreviewResponse:
    """Preview computed payout amounts and eligibility for a round."""
    return await service.preview_round_payout(round_id, user)


@router.post(
    "/rounds/{round_id}/payout",
    response_model=PayoutResponse,
    status_code=status.HTTP_201_CREATED,
)
async def prepare_round_payout(
    round_id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PayoutServiceDep,
    req: PayoutPrepareRequest | None = None,
) -> PayoutResponse:
    """Prepare a round payout and open its multi-sig approval request."""
    if idem.replay_response is not None:
        return PayoutResponse.model_validate(idem.replay_response)
    res = await service.prepare_payout(round_id, user, req or PayoutPrepareRequest())
    await idem.save(res.model_dump(mode="json"), status_code=201)
    return res


@router.get("/payouts/{payout_id}", response_model=PayoutResponse)
async def get_payout(
    payout_id: uuid.UUID,
    user: AuthUser,
    service: PayoutServiceDep,
) -> PayoutResponse:
    """Get payout details."""
    return await service.get_payout(payout_id, user)


@router.get("/groups/{group_id}/payouts", response_model=Page[PayoutResponse])
async def list_group_payouts(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: PayoutServiceDep,
    status: str | None = None,
) -> Page[PayoutResponse]:
    """List payouts for a group."""
    return await service.list_group_payouts(group_id, user, page=page, status_filter=status)


@router.post("/payouts/{payout_id}/complete", response_model=PayoutResponse)
async def complete_payout(
    payout_id: uuid.UUID,
    req: PayoutCompleteRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PayoutServiceDep,
) -> PayoutResponse:
    """Disburse an approved payout and post ledger entries (requires recent auth)."""
    if idem.replay_response is not None:
        return PayoutResponse.model_validate(idem.replay_response)
    res = await service.complete_payout(payout_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res


@router.post("/payouts/{payout_id}/cancel", response_model=PayoutResponse)
async def cancel_payout(
    payout_id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PayoutServiceDep,
    req: PayoutCancelRequest | None = None,
) -> PayoutResponse:
    """Cancel a pending or approved payout before disbursement."""
    if idem.replay_response is not None:
        return PayoutResponse.model_validate(idem.replay_response)
    res = await service.cancel_payout(payout_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res

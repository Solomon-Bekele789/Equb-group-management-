"""API router for Expenses & Reconciliations B10b (D03 B10)."""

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
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend
from app.modules.expenses.schemas import (
    ExpenseCreateRequest,
    ExpenseResponse,
    ReconciliationCreateRequest,
    ReconciliationResolveRequest,
    ReconciliationResponse,
)
from app.modules.expenses.service import ExpenseReconciliationService
from app.modules.ledger.service import LedgerService

router = APIRouter(tags=["expenses-reconciliations"])


def get_expense_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ExpenseReconciliationService:
    register_default_executors()
    audit = AuditService(session, request)
    docs = DocumentService(session, get_storage_backend(), clock, audit)
    ledger = LedgerService(session, clock, audit)
    approvals = ApprovalService(session, clock, audit)
    return ExpenseReconciliationService(session, clock, ledger, approvals, docs, audit)


ExpenseServiceDep = Annotated[ExpenseReconciliationService, Depends(get_expense_service)]


@router.post(
    "/groups/{group_id}/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_expense(
    group_id: uuid.UUID,
    req: ExpenseCreateRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: ExpenseServiceDep,
) -> ExpenseResponse:
    """Create a pending group expense and open its multi-sig approval request [idem]."""
    if idem.replay_response is not None:
        return ExpenseResponse.model_validate(idem.replay_response)
    res = await service.create_expense(group_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=201)
    return res


@router.get("/groups/{group_id}/expenses", response_model=Page[ExpenseResponse])
async def list_group_expenses(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: ExpenseServiceDep,
    status: str | None = None,
) -> Page[ExpenseResponse]:
    """List expenses for a group."""
    return await service.list_expenses(group_id, user, page=page, status_filter=status)


@router.get("/expenses/{expense_id}", response_model=ExpenseResponse)
async def get_expense(
    expense_id: uuid.UUID,
    user: AuthUser,
    service: ExpenseServiceDep,
) -> ExpenseResponse:
    """Get expense details."""
    return await service.get_expense(expense_id, user)


@router.post("/expenses/{expense_id}/cancel", response_model=ExpenseResponse)
async def cancel_expense(
    expense_id: uuid.UUID,
    user: AuthUser,
    service: ExpenseServiceDep,
) -> ExpenseResponse:
    """Cancel a pending expense."""
    return await service.cancel_expense(expense_id, user)


@router.post(
    "/groups/{group_id}/reconciliations",
    response_model=ReconciliationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reconciliation(
    group_id: uuid.UUID,
    req: ReconciliationCreateRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: ExpenseServiceDep,
) -> ReconciliationResponse:
    """Record counted cash/bank/mobile-money balances vs ledger [idem]."""
    if idem.replay_response is not None:
        return ReconciliationResponse.model_validate(idem.replay_response)
    res = await service.create_reconciliation(group_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=201)
    return res


@router.get("/groups/{group_id}/reconciliations", response_model=Page[ReconciliationResponse])
async def list_group_reconciliations(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: ExpenseServiceDep,
) -> Page[ReconciliationResponse]:
    """List reconciliations for a group."""
    return await service.list_reconciliations(group_id, user, page=page)


@router.get("/reconciliations/{reconciliation_id}", response_model=ReconciliationResponse)
async def get_reconciliation(
    reconciliation_id: uuid.UUID,
    user: AuthUser,
    service: ExpenseServiceDep,
) -> ReconciliationResponse:
    """Get reconciliation details."""
    return await service.get_reconciliation(reconciliation_id, user)


@router.post(
    "/reconciliations/{reconciliation_id}/resolve",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resolve_reconciliation(
    reconciliation_id: uuid.UUID,
    req: ReconciliationResolveRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: ExpenseServiceDep,
) -> ApprovalRequestResponse:
    """Request approval to resolve an open reconciliation via adjustment or acceptance [idem]."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    res = await service.request_resolution(reconciliation_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=202)
    return res

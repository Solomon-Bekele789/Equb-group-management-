"""API router for Group Closure & Settlement B21 (D03 B21)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.idempotency import IdempotencyDep
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.closure.schemas import ClosureCheckResponse, GroupCloseRequest
from app.modules.closure.service import ClosureService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend

router = APIRouter(tags=["closure"])


def get_closure_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ClosureService:
    audit = AuditService(session, request)
    approvals = ApprovalService(session, clock, audit)
    docs = DocumentService(session, get_storage_backend(), clock, audit)
    return ClosureService(session, clock, approvals, docs, audit)


@router.get("/groups/{id}/closure-check", response_model=ClosureCheckResponse)
async def get_closure_check(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[ClosureService, Depends(get_closure_service)],
) -> ClosureCheckResponse:
    """Return group closure readiness checklist (Owner only)."""
    return await service.check_closure(id, user)


@router.post("/groups/{id}/close", response_model=ApprovalRequestResponse)
async def close_group(
    id: uuid.UUID,
    user: AuthUser,
    req: GroupCloseRequest,
    idem: IdempotencyDep,
    service: Annotated[ClosureService, Depends(get_closure_service)],
) -> ApprovalRequestResponse | Response:
    """Initiate group closure via approval workflow (Owner only) [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    res = await service.request_close(id, user, req)
    await idem.save(res)
    return res

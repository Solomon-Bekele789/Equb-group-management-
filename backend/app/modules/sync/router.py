"""API router for Offline Mobile Sync B20 (D03 B20)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.idempotency import IdempotencyDep
from app.modules.sync.schemas import SyncChangesRequest, SyncChangesResponse, SyncSinceResponse
from app.modules.sync.service import SyncService

router = APIRouter(tags=["sync"])


def get_sync_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> SyncService:
    return SyncService(session, clock, AuditService(session, request))


@router.get("/sync/since", response_model=SyncSinceResponse)
async def sync_since(
    group_id: Annotated[uuid.UUID, Query()],
    user: AuthUser,
    service: Annotated[SyncService, Depends(get_sync_service)],
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> SyncSinceResponse:
    """Return role-scoped upserts and tombstones after the opaque sync cursor."""
    return await service.pull_since(group_id=group_id, user=user, cursor=cursor)


@router.post("/sync/changes", response_model=SyncChangesResponse)
async def sync_changes(
    user: AuthUser,
    req: SyncChangesRequest,
    idem: IdempotencyDep,
    service: Annotated[SyncService, Depends(get_sync_service)],
) -> SyncChangesResponse | Response:
    """Process up to 20 ordered offline mutations safely [idem]."""
    if idem.replay_response is not None:
        return idem.replay_response
    res = await service.apply_changes(user=user, req=req)
    await idem.save(res)
    return res

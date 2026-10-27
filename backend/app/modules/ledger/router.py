"""API router for Ledger module B10a (D03 B10)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.audit import AuditService
from app.core.auth import AuthUser, MemberContext, check_roles, require_member
from app.core.database import DbSession
from app.modules.ledger.schemas import (
    CashbookResponse,
    LedgerEntryResponse,
    LedgerListResponse,
    OpeningBalanceRequest,
)
from app.modules.ledger.service import LedgerService

router = APIRouter(tags=["ledger"])


def _get_service(session: DbSession, request: Request) -> LedgerService:
    return LedgerService(session, AuditService(session, request))


async def _get_member_ctx(
    group_id: uuid.UUID, user: AuthUser, session: DbSession
) -> MemberContext:
    return await require_member(group_id, user, session)


# ──────────────────────────────────────────────────────────────────
# GET /groups/{id}/ledger
# ──────────────────────────────────────────────────────────────────


@router.get("/groups/{id}/ledger", response_model=LedgerListResponse)
async def list_ledger(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[LedgerService, Depends(_get_service)],
    entry_type: Annotated[str | None, Query(alias="type")] = None,
    method: Annotated[str | None, Query()] = None,
    round_id: Annotated[uuid.UUID | None, Query()] = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[uuid.UUID | None, Query()] = None,
) -> LedgerListResponse:
    """List ledger entries for a group. Officers and auditors see all; members see cashbook only."""
    ctx = await _get_member_ctx(id, user, session)
    # Members can only see cashbook totals (enforced by separate cashbook endpoint)
    check_roles(ctx, {"owner", "treasurer", "secretary", "auditor"})

    entries = await service.list_entries(
        id,
        entry_type=entry_type,
        method=method,
        round_id=round_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        cursor=cursor,
    )
    items = [LedgerEntryResponse.model_validate(e) for e in entries]
    next_cursor = items[-1].id if len(items) == limit else None
    return LedgerListResponse(items=items, next_cursor=next_cursor)


# ──────────────────────────────────────────────────────────────────
# GET /ledger/{id}
# ──────────────────────────────────────────────────────────────────


@router.get("/ledger/{id}", response_model=LedgerEntryResponse)
async def get_ledger_entry(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[LedgerService, Depends(_get_service)],
) -> LedgerEntryResponse:
    """Get a single ledger entry by ID."""
    entry = await service.get_entry(id)
    ctx = await _get_member_ctx(entry.group_id, user, session)
    check_roles(ctx, {"owner", "treasurer", "secretary", "auditor"})
    return LedgerEntryResponse.model_validate(entry)


# ──────────────────────────────────────────────────────────────────
# GET /groups/{id}/cashbook
# ──────────────────────────────────────────────────────────────────


@router.get("/groups/{id}/cashbook", response_model=CashbookResponse)
async def get_cashbook(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[LedgerService, Depends(_get_service)],
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
) -> CashbookResponse:
    """Cashbook summary (in/out/balance). All active members may read."""
    await _get_member_ctx(id, user, session)
    return await service.get_cashbook(id, from_date=from_date, to_date=to_date)


# ──────────────────────────────────────────────────────────────────
# POST /groups/{id}/ledger/opening-balance  [idem]
# ──────────────────────────────────────────────────────────────────


@router.post(
    "/groups/{id}/ledger/opening-balance",
    response_model=LedgerEntryResponse,
    status_code=201,
)
async def post_opening_balance(
    id: uuid.UUID,
    req: OpeningBalanceRequest,
    user: AuthUser,
    session: DbSession,
    service: Annotated[LedgerService, Depends(_get_service)],
) -> LedgerEntryResponse:
    """Post the opening balance (owner only, before any other ledger entry)."""
    ctx = await _get_member_ctx(id, user, session)
    return await service.post_opening_balance(id, req, user, ctx)

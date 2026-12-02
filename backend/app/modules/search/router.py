"""API router and role-scoped search queries for B17 (D03 B17, D06 §9)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.core.auth import AuthUser, require_member
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.models.communication import Announcement, Meeting
from app.models.document import Document
from app.models.ledger import LedgerEntry
from app.models.membership import Membership
from app.models.payment import Payment, Receipt
from app.models.poll import Poll
from app.modules.search.schemas import GroupSearchResponse, SearchHit

router = APIRouter(tags=["search"])

ALLOWED_SEARCH_TYPES = {
    "members",
    "payments",
    "ledger",
    "receipts",
    "documents",
    "announcements",
    "meetings",
    "polls",
}
_FULL_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}


@router.get("/groups/{group_id}/search", response_model=GroupSearchResponse)
async def search_group(
    group_id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    q: Annotated[str, Query(min_length=2, max_length=64)],
    types: str | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> GroupSearchResponse:
    """Search within one group using prefix/trigram matching with strict role scoping."""
    ctx = await require_member(group_id, user, session)
    if types:
        requested = {t.strip() for t in types.split(",") if t.strip()}
        if not requested.issubset(ALLOWED_SEARCH_TYPES):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message=f"Allowed search types: {sorted(ALLOWED_SEARCH_TYPES)}",
            )
    else:
        requested = set(ALLOWED_SEARCH_TYPES)

    pattern = f"%{q.strip()}%"
    is_privileged = ctx.role in _FULL_READ_ROLES
    results: dict[str, list[SearchHit]] = {}

    if "members" in requested:
        rows = (
            (
                await session.execute(
                    select(Membership)
                    .where(
                        Membership.group_id == group_id,
                        Membership.display_name.ilike(pattern),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        results["members"] = [
            SearchHit(
                type="members",
                id=m.id,
                title=m.display_name,
                subtitle=f"#{m.member_no} ({m.role})",
            )
            for m in rows
        ]

    if "payments" in requested:
        p_stmt = select(Payment).where(
            Payment.group_id == group_id,
            Payment.reference.ilike(pattern),
        )
        if not is_privileged:
            p_stmt = p_stmt.where(Payment.membership_id == ctx.membership_id)
        rows_p = (await session.execute(p_stmt.limit(limit))).scalars().all()
        results["payments"] = [
            SearchHit(
                type="payments",
                id=p.id,
                title=p.reference or str(p.amount),
                subtitle=f"{p.amount} ({p.status})",
            )
            for p in rows_p
        ]

    if "receipts" in requested:
        r_stmt = select(Receipt).where(
            Receipt.group_id == group_id,
            Receipt.receipt_no.ilike(pattern),
        )
        if not is_privileged:
            r_stmt = r_stmt.join(Payment, Payment.id == Receipt.payment_id).where(
                Payment.membership_id == ctx.membership_id
            )
        rows_r = (await session.execute(r_stmt.limit(limit))).scalars().all()
        results["receipts"] = [
            SearchHit(type="receipts", id=r.id, title=r.receipt_no) for r in rows_r
        ]

    if "ledger" in requested and is_privileged:
        rows_l = (
            (
                await session.execute(
                    select(LedgerEntry)
                    .where(
                        LedgerEntry.group_id == group_id,
                        LedgerEntry.reference.ilike(pattern),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        results["ledger"] = [
            SearchHit(
                type="ledger",
                id=e.id,
                title=e.reference or f"#{e.entry_no}",
                subtitle=f"{e.type} {e.amount}",
            )
            for e in rows_l
        ]

    if "documents" in requested:
        d_stmt = select(Document).where(
            Document.group_id == group_id,
            Document.deleted_at.is_(None),
            Document.original_name.ilike(pattern),
        )
        if not is_privileged:
            d_stmt = d_stmt.where(Document.uploaded_by == user.user_id)
        rows_d = (await session.execute(d_stmt.limit(limit))).scalars().all()
        results["documents"] = [
            SearchHit(type="documents", id=d.id, title=d.original_name or str(d.id)) for d in rows_d
        ]

    if "announcements" in requested:
        rows_a = (
            (
                await session.execute(
                    select(Announcement)
                    .where(
                        Announcement.group_id == group_id,
                        Announcement.deleted_at.is_(None),
                        Announcement.title.ilike(pattern),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        results["announcements"] = [
            SearchHit(type="announcements", id=a.id, title=a.title) for a in rows_a
        ]

    if "meetings" in requested:
        rows_mt = (
            (
                await session.execute(
                    select(Meeting)
                    .where(Meeting.group_id == group_id, Meeting.title.ilike(pattern))
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        results["meetings"] = [
            SearchHit(type="meetings", id=mt.id, title=mt.title) for mt in rows_mt
        ]

    if "polls" in requested:
        rows_pl = (
            (
                await session.execute(
                    select(Poll)
                    .where(Poll.group_id == group_id, Poll.title.ilike(pattern))
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        results["polls"] = [SearchHit(type="polls", id=pl.id, title=pl.title) for pl in rows_pl]

    return GroupSearchResponse(query=q.strip(), results=results)

"""Service layer for Offline Mobile Sync B20 (D03 B20)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, MemberContext, require_member
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.money import format_money
from app.core.pagination import decode_cursor, encode_cursor
from app.models.communication import Announcement, Meeting
from app.models.document import Document
from app.models.group import Group
from app.models.idempotency import IdempotencyKey
from app.models.membership import Membership
from app.models.notification import Notification
from app.models.payment import Payment
from app.models.poll import Poll
from app.models.round import Obligation, Round
from app.modules.approvals.service import ApprovalService
from app.modules.communication.schemas import MeetingRsvpRequest
from app.modules.communication.service import CommunicationService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend
from app.modules.governance.schemas import VoteCastRequest
from app.modules.governance.service import GovernanceService
from app.modules.ledger.service import LedgerService
from app.modules.notifications.service import NotificationService
from app.modules.payments.schemas import PaymentSubmitRequest
from app.modules.payments.service import PaymentService
from app.modules.sync.schemas import (
    SyncChangeItem,
    SyncChangeItemResult,
    SyncChangesRequest,
    SyncChangesResponse,
    SyncSinceResponse,
    SyncTombstone,
    SyncUpsertsBundle,
)

_SYNC_FULL_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}
_STALE_AGE = timedelta(days=14)
_SYNC_ALLOWED_TYPES = {"payment_submit", "vote_cast", "meeting_rsvp", "notifications_read"}


def _row_ts(created_at: datetime, updated_at: datetime | None) -> datetime:
    return updated_at if updated_at is not None else created_at


def _after_cursor_clause(
    ts_col: Any,
    id_col: Any,
    since_ts: datetime | None,
    last_id: uuid.UUID | None,
) -> Any | None:
    if since_ts is None:
        return None
    if last_id is None:
        return ts_col > since_ts
    return or_(ts_col > since_ts, and_(ts_col == since_ts, id_col > last_id))


class SyncService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.audit = audit

    async def pull_since(
        self,
        *,
        group_id: uuid.UUID,
        user: CurrentUser,
        cursor: str | None = None,
    ) -> SyncSinceResponse:
        ctx: MemberContext = await require_member(group_id, user, self.session)
        is_officer = ctx.role in _SYNC_FULL_READ_ROLES

        since_ts: datetime | None = None
        last_id: uuid.UUID | None = None
        if cursor:
            raw_ts, raw_id = decode_cursor(cursor, expected_length=2)
            since_ts = datetime.fromisoformat(str(raw_ts))
            try:
                last_id = uuid.UUID(str(raw_id))
            except ValueError as exc:
                raise AppError(ErrorCode.INVALID_CURSOR) from exc

        now = self.clock.now()
        seen_points: list[tuple[datetime, uuid.UUID]] = []

        # 1. Group
        grp_ts = func.coalesce(Group.updated_at, Group.created_at)
        grp_stmt = select(Group).where(Group.id == group_id)
        if clause := _after_cursor_clause(grp_ts, Group.id, since_ts, last_id):
            grp_stmt = grp_stmt.where(clause)
        groups = list((await self.session.execute(grp_stmt)).scalars().all())
        for g in groups:
            seen_points.append((_row_ts(g.created_at, g.updated_at), g.id))

        # 2. Memberships (active/suspended upserts; removed tombstones)
        mem_ts = func.coalesce(Membership.updated_at, Membership.created_at)
        mem_stmt = select(Membership).where(Membership.group_id == group_id)
        if clause := _after_cursor_clause(mem_ts, Membership.id, since_ts, last_id):
            mem_stmt = mem_stmt.where(clause)
        members = list((await self.session.execute(mem_stmt)).scalars().all())
        membership_upserts: list[dict[str, Any]] = []
        tombstones: list[SyncTombstone] = []
        for m in members:
            ts = _row_ts(m.created_at, m.updated_at)
            seen_points.append((ts, m.id))
            if m.status == "removed":
                tombstones.append(
                    SyncTombstone(
                        resource_type="membership",
                        id=m.id,
                        deleted_at=m.left_at or ts,
                    )
                )
            else:
                membership_upserts.append(
                    {
                        "id": str(m.id),
                        "group_id": str(m.group_id),
                        "member_no": m.member_no,
                        "display_name": m.display_name,
                        "role": m.role,
                        "status": m.status,
                        "payout_position": m.payout_position,
                        "updated_at": ts.isoformat(),
                    }
                )

        # 3. Rounds (use closed_at/opened_at when available)
        rnd_ts = func.coalesce(Round.closed_at, Round.opened_at)
        rnd_stmt = select(Round).where(Round.group_id == group_id).order_by(Round.round_no.asc())
        if since_ts is not None:
            rnd_stmt = rnd_stmt.where(
                or_(
                    rnd_ts.is_(None),
                    rnd_ts > since_ts,
                    and_(rnd_ts == since_ts, Round.id > last_id) if last_id else rnd_ts > since_ts,
                )
            )
        rounds = list((await self.session.execute(rnd_stmt)).scalars().all())
        for r in rounds:
            r_ts = r.closed_at or r.opened_at
            if r_ts is not None:
                seen_points.append((r_ts, r.id))

        # 4. Obligations (role-scoped!)
        ob_ts = func.coalesce(Obligation.updated_at, Obligation.created_at)
        ob_stmt = select(Obligation).where(Obligation.group_id == group_id)
        if not is_officer:
            ob_stmt = ob_stmt.where(Obligation.membership_id == ctx.membership_id)
        if clause := _after_cursor_clause(ob_ts, Obligation.id, since_ts, last_id):
            ob_stmt = ob_stmt.where(clause)
        obligations = list((await self.session.execute(ob_stmt)).scalars().all())
        for o in obligations:
            seen_points.append((_row_ts(o.created_at, o.updated_at), o.id))

        # 5. Payments (role-scoped!)
        pay_ts = func.coalesce(Payment.updated_at, Payment.created_at)
        pay_stmt = select(Payment).where(Payment.group_id == group_id)
        if not is_officer:
            pay_stmt = pay_stmt.where(Payment.membership_id == ctx.membership_id)
        if clause := _after_cursor_clause(pay_ts, Payment.id, since_ts, last_id):
            pay_stmt = pay_stmt.where(clause)
        payments = list((await self.session.execute(pay_stmt)).scalars().all())
        for p in payments:
            seen_points.append((_row_ts(p.created_at, p.updated_at), p.id))

        # 6. Announcements (live vs tombstones)
        ann_ts = func.coalesce(Announcement.updated_at, Announcement.created_at)
        ann_stmt = select(Announcement).where(Announcement.group_id == group_id)
        if clause := _after_cursor_clause(ann_ts, Announcement.id, since_ts, last_id):
            ann_stmt = ann_stmt.where(clause)
        announcements = list((await self.session.execute(ann_stmt)).scalars().all())
        ann_upserts: list[dict[str, Any]] = []
        for a in announcements:
            ts = _row_ts(a.created_at, a.updated_at)
            seen_points.append((ts, a.id))
            if a.deleted_at is not None:
                tombstones.append(
                    SyncTombstone(
                        resource_type="announcement",
                        id=a.id,
                        deleted_at=a.deleted_at,
                    )
                )
            else:
                ann_upserts.append(
                    {
                        "id": str(a.id),
                        "title": a.title,
                        "body": a.body,
                        "pinned": a.pinned,
                        "published_at": a.published_at.isoformat(),
                    }
                )

        # 7. Meetings
        mtg_ts = func.coalesce(Meeting.updated_at, Meeting.created_at)
        mtg_stmt = select(Meeting).where(Meeting.group_id == group_id)
        if clause := _after_cursor_clause(mtg_ts, Meeting.id, since_ts, last_id):
            mtg_stmt = mtg_stmt.where(clause)
        meetings = list((await self.session.execute(mtg_stmt)).scalars().all())
        for mtg in meetings:
            seen_points.append((_row_ts(mtg.created_at, mtg.updated_at), mtg.id))

        # 8. Polls
        poll_ts = func.coalesce(Poll.closed_at, Poll.created_at)
        poll_stmt = select(Poll).where(Poll.group_id == group_id)
        if clause := _after_cursor_clause(poll_ts, Poll.id, since_ts, last_id):
            poll_stmt = poll_stmt.where(clause)
        polls = list((await self.session.execute(poll_stmt)).scalars().all())
        for poll in polls:
            seen_points.append((_row_ts(poll.created_at, poll.closed_at), poll.id))

        # 9. Notifications (caller's own only)
        notif_stmt = select(Notification).where(
            Notification.user_id == user.user_id,
            Notification.group_id == group_id,
        )
        if clause := _after_cursor_clause(
            Notification.created_at, Notification.id, since_ts, last_id
        ):
            notif_stmt = notif_stmt.where(clause)
        notifs = list((await self.session.execute(notif_stmt)).scalars().all())
        for n in notifs:
            seen_points.append((n.created_at, n.id))

        # 10. Deleted document tombstones (scoped)
        doc_stmt = select(Document).where(
            Document.group_id == group_id,
            Document.deleted_at.is_not(None),
        )
        if not is_officer:
            doc_stmt = doc_stmt.where(Document.uploaded_by == user.user_id)
        if clause := _after_cursor_clause(Document.deleted_at, Document.id, since_ts, last_id):
            doc_stmt = doc_stmt.where(clause)
        deleted_docs = list((await self.session.execute(doc_stmt)).scalars().all())
        for d in deleted_docs:
            assert d.deleted_at is not None
            seen_points.append((d.deleted_at, d.id))
            tombstones.append(
                SyncTombstone(resource_type="document", id=d.id, deleted_at=d.deleted_at)
            )

        if seen_points:
            max_ts, max_id = max(seen_points, key=lambda p: (p[0], str(p[1])))
            next_cursor = encode_cursor([max_ts.isoformat(), str(max_id)])
        elif cursor:
            next_cursor = cursor
        else:
            next_cursor = encode_cursor([now.isoformat(), str(uuid.UUID(int=0))])

        upserts = SyncUpsertsBundle(
            groups=[
                {
                    "id": str(g.id),
                    "group_no": g.group_no,
                    "name": g.name,
                    "status": g.status,
                    "currency": g.currency,
                    "contribution_amount": format_money(g.contribution_amount),
                    "version": g.version,
                }
                for g in groups
            ],
            memberships=membership_upserts,
            rounds=[
                {
                    "id": str(r.id),
                    "round_no": r.round_no,
                    "status": r.status,
                    "due_on": r.due_on.isoformat(),
                    "grace_ends_on": r.grace_ends_on.isoformat(),
                    "recipient_membership_id": (
                        str(r.recipient_membership_id) if r.recipient_membership_id else None
                    ),
                }
                for r in rounds
            ],
            obligations=[
                {
                    "id": str(o.id),
                    "round_id": str(o.round_id),
                    "membership_id": str(o.membership_id),
                    "status": o.status,
                    "base_amount": format_money(o.base_amount),
                    "penalty_amount": format_money(o.penalty_amount),
                    "verified_amount": format_money(o.verified_amount),
                    "due_on": o.due_on.isoformat(),
                    "version": o.version,
                }
                for o in obligations
            ],
            payments=[
                {
                    "id": str(p.id),
                    "obligation_id": str(p.obligation_id),
                    "membership_id": str(p.membership_id),
                    "amount": format_money(p.amount),
                    "method": p.method,
                    "reference": p.reference,
                    "status": p.status,
                    "paid_on": p.paid_on.isoformat(),
                    "version": p.version,
                }
                for p in payments
            ],
            announcements=ann_upserts,
            meetings=[
                {
                    "id": str(m.id),
                    "title": m.title,
                    "status": m.status,
                    "scheduled_at": m.scheduled_at.isoformat(),
                    "version": m.version,
                }
                for m in meetings
            ],
            polls=[
                {
                    "id": str(p.id),
                    "kind": p.kind,
                    "title": p.title,
                    "status": p.status,
                    "closes_at": p.closes_at.isoformat(),
                }
                for p in polls
            ],
            notifications=[
                {
                    "id": str(n.id),
                    "type": n.type,
                    "template_key": n.template_key,
                    "params": n.params,
                    "read_at": n.read_at.isoformat() if n.read_at else None,
                    "created_at": n.created_at.isoformat(),
                }
                for n in notifs
            ],
        )
        return SyncSinceResponse(
            cursor=next_cursor,
            server_time=now,
            upserts=upserts,
            tombstones=tombstones,
        )

    async def apply_changes(
        self,
        *,
        user: CurrentUser,
        req: SyncChangesRequest,
    ) -> SyncChangesResponse:
        results: list[SyncChangeItemResult] = []
        for item in req.items:
            res = await self._process_single_item(user=user, item=item)
            results.append(res)
        return SyncChangesResponse(results=results)

    async def _process_single_item(
        self,
        *,
        user: CurrentUser,
        item: SyncChangeItem,
    ) -> SyncChangeItemResult:
        now = self.clock.now()
        client_ts = (
            item.client_timestamp
            if item.client_timestamp.tzinfo is not None
            else item.client_timestamp.replace(tzinfo=UTC)
        )
        if (now - client_ts) > _STALE_AGE:
            return SyncChangeItemResult(
                op_id=item.op_id,
                type=item.type,
                status="rejected",
                error_code="STALE",
                message="Queued offline item is older than 14 days.",
            )

        if item.type not in _SYNC_ALLOWED_TYPES:
            return SyncChangeItemResult(
                op_id=item.op_id,
                type=item.type,
                status="rejected",
                error_code=ErrorCode.VALIDATION_ERROR.value,
                message=f"Unsupported sync operation type '{item.type}'.",
            )

        idem_key = f"sync:{item.type}:{item.op_id}"
        existing_idem = (
            await self.session.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.user_id == user.user_id,
                    IdempotencyKey.key == idem_key,
                )
            )
        ).scalar_one_or_none()
        if existing_idem is not None:
            return SyncChangeItemResult(
                op_id=item.op_id,
                type=item.type,
                status="duplicate",
                result=existing_idem.response_body,
            )

        try:
            async with self.session.begin_nested():
                out_payload = await self._dispatch_sync_item(user=user, item=item)
                req_digest = hashlib.sha256(
                    json.dumps(item.payload, sort_keys=True, default=str).encode()
                ).hexdigest()
                self.session.add(
                    IdempotencyKey(
                        user_id=user.user_id,
                        key=idem_key,
                        method="SYNC",
                        path=item.type,
                        request_hash=req_digest,
                        response_status=200,
                        response_body=out_payload,
                        created_at=now,
                        expires_at=now + timedelta(hours=48),
                    )
                )
                await self.session.flush()
            return SyncChangeItemResult(
                op_id=item.op_id,
                type=item.type,
                status="applied",
                result=out_payload,
            )
        except AppError as exc:
            return SyncChangeItemResult(
                op_id=item.op_id,
                type=item.type,
                status="rejected",
                error_code=exc.code.value,
                message=exc.message,
            )
        except (ValidationError, ValueError, KeyError, TypeError) as exc:
            return SyncChangeItemResult(
                op_id=item.op_id,
                type=item.type,
                status="rejected",
                error_code=ErrorCode.VALIDATION_ERROR.value,
                message=str(exc),
            )

    async def _dispatch_sync_item(
        self,
        *,
        user: CurrentUser,
        item: SyncChangeItem,
    ) -> dict[str, Any]:
        payload = item.payload
        if item.type == "payment_submit":
            obligation_id = uuid.UUID(str(payload["obligation_id"]))
            body_data = {k: v for k, v in payload.items() if k != "obligation_id"}
            req = PaymentSubmitRequest.model_validate(body_data)
            docs = DocumentService(self.session, get_storage_backend(), self.clock, self.audit)
            ledger = LedgerService(self.session, self.clock, self.audit)
            svc = PaymentService(self.session, self.clock, ledger, docs, self.audit)
            pay_res = await svc.submit_payment(obligation_id, user, req)
            return pay_res.model_dump(mode="json")

        if item.type == "vote_cast":
            poll_id = uuid.UUID(str(payload["poll_id"]))
            vote_req = VoteCastRequest(
                choice=payload.get("choice"),
                option_id=uuid.UUID(str(payload["option_id"]))
                if payload.get("option_id") is not None
                else None,
            )
            gov = GovernanceService(
                self.session,
                self.clock,
                ApprovalService(self.session, self.clock, self.audit),
                self.audit,
            )
            vote_res = await gov.cast_vote(poll_id, user, vote_req)
            return vote_res.model_dump(mode="json")

        if item.type == "meeting_rsvp":
            meeting_id = uuid.UUID(str(payload["meeting_id"]))
            rsvp_req = MeetingRsvpRequest(rsvp=payload["rsvp"])
            comm = CommunicationService(self.session, self.clock, self.audit)
            att_res = await comm.rsvp_meeting(meeting_id, user, rsvp_req)
            return att_res.model_dump(mode="json")

        # notifications_read
        notif_svc = NotificationService(self.session, self.clock)
        if payload.get("notification_id") is not None:
            nid = uuid.UUID(str(payload["notification_id"]))
            n_res = await notif_svc.mark_read(nid, user)
            return n_res.model_dump(mode="json")
        raw_ids = payload.get("notification_ids")
        if isinstance(raw_ids, list) and raw_ids:
            read_ids: list[str] = []
            for raw_id in raw_ids:
                nid = uuid.UUID(str(raw_id))
                await notif_svc.mark_read(nid, user)
                read_ids.append(str(nid))
            return {"read_ids": read_ids}
        return (await notif_svc.mark_all_read(user)).model_dump(mode="json")

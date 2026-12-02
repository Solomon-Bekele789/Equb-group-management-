"""Service layer for Reports & Exports module B16 (D03 B16)."""

from __future__ import annotations

import uuid
from datetime import UTC, date
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, MemberContext, require_member, require_role
from app.core.calendar import gregorian_to_ethiopian
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, format_money, quantize_money
from app.models.communication import MeetingAttendance
from app.models.document import Document
from app.models.group import Group
from app.models.ledger import LedgerEntry
from app.models.membership import Membership
from app.models.payout import Payout
from app.models.poll import Vote
from app.models.report import ReportJob
from app.models.round import Obligation, Round
from app.models.user import User
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import DOCUMENTS_BUCKET
from app.modules.reports.exporters import render_report_pdf, render_report_xlsx
from app.modules.reports.schemas import (
    ReportFormat,
    ReportJobResponse,
    ReportJobStatus,
    ReportPayloadResponse,
)

SYNC_ROW_LIMIT = 2000
MAX_RANGE_DAYS = 1096  # ~3 years per D03 B16
_FULL_REPORT_ROLES = {"owner", "treasurer", "secretary", "auditor"}


def _format_date_pref(d: date | None, calendar: str) -> str:
    if d is None:
        return ""
    if calendar == "ethiopian":
        ey, em, ed = gregorian_to_ethiopian(d)
        return f"{ey:04d}-{em:02d}-{ed:02d} EC"
    return d.isoformat()


def _validate_date_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to:
        if date_from > date_to:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Start date must be on or before end date.",
            )
        if (date_to - date_from).days > MAX_RANGE_DAYS:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Report date range cannot exceed 3 years.",
            )


class ReportService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        documents: DocumentService,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.documents = documents
        self.audit = audit

    async def _user_calendar(self, user_id: uuid.UUID) -> str:
        u = (
            await self.session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        return u.calendar if u is not None else "gregorian"

    async def _get_group(self, group_id: uuid.UUID) -> Group:
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return group

    async def _dispatch_format(
        self,
        *,
        report: ReportPayloadResponse,
        fmt: ReportFormat,
        user_id: uuid.UUID,
        params: dict[str, Any],
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        if fmt == "json":
            return report

        if len(report.rows) > SYNC_ROW_LIMIT:
            job = ReportJob(
                id=uuid.uuid4(),
                group_id=report.group_id,
                requested_by=user_id,
                type=report.report_type,
                params=params,
                format=fmt,
                status="queued",
                created_at=self.clock.now(),
            )
            self.session.add(job)
            await self.session.flush()
            return ReportJobResponse(
                id=job.id,
                group_id=job.group_id,
                requested_by=job.requested_by,
                type=job.type,
                params=job.params,
                format=cast(ReportFormat, job.format),
                status=cast(ReportJobStatus, job.status),
                created_at=job.created_at,
            )

        if fmt == "pdf":
            return (
                render_report_pdf(report),
                "application/pdf",
                f"{report.report_type}.pdf",
            )
        return (
            render_report_xlsx(report),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{report.report_type}.xlsx",
        )

    async def _build_collection_data(
        self,
        group: Group,
        *,
        round_id: uuid.UUID | None,
        calendar: str,
    ) -> ReportPayloadResponse:
        rounds = {
            r.id: r
            for r in (await self.session.execute(select(Round).where(Round.group_id == group.id)))
            .scalars()
            .all()
        }
        members = {
            m.id: m
            for m in (
                await self.session.execute(
                    select(Membership).where(Membership.group_id == group.id)
                )
            )
            .scalars()
            .all()
        }
        stmt = select(Obligation).where(Obligation.group_id == group.id)
        if round_id is not None:
            stmt = stmt.where(Obligation.round_id == round_id)
        obs = list((await self.session.execute(stmt)).scalars().all())

        rows: list[dict[str, Any]] = []
        tot_due = ZERO
        tot_paid = ZERO
        for ob in obs:
            m = members.get(ob.membership_id)
            rnd = rounds.get(ob.round_id)
            due = quantize_money(ob.base_amount + ob.penalty_amount)
            tot_due = quantize_money(tot_due + due)
            tot_paid = quantize_money(tot_paid + ob.verified_amount)
            rows.append(
                {
                    "round_no": rnd.round_no if rnd else 0,
                    "member_no": m.member_no if m else 0,
                    "member_name": m.display_name if m else "",
                    "status": ob.status,
                    "due_on": _format_date_pref(ob.due_on, calendar),
                    "total_due": format_money(due),
                    "verified_amount": format_money(ob.verified_amount),
                }
            )
        return ReportPayloadResponse(
            report_type="collection",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=[
                "round_no",
                "member_no",
                "member_name",
                "status",
                "due_on",
                "total_due",
                "verified_amount",
            ],
            rows=rows,
            summary={
                "total_due": format_money(tot_due),
                "total_verified": format_money(tot_paid),
            },
        )

    async def get_collection_report(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        round_id: uuid.UUID | None = None,
        fmt: ReportFormat = "json",
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        ctx = await require_member(group_id, user, self.session)
        # Members may inspect collection summary state & amounts (no private references) per D03 B16
        group = await self._get_group(group_id)
        cal = await self._user_calendar(user.user_id)
        report = await self._build_collection_data(group, round_id=round_id, calendar=cal)
        if ctx.role not in _FULL_REPORT_ROLES and len(report.rows) > SYNC_ROW_LIMIT:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        return await self._dispatch_format(
            report=report,
            fmt=fmt,
            user_id=user.user_id,
            params={"round_id": str(round_id) if round_id else None},
        )

    async def get_outstanding_report(
        self, group_id: uuid.UUID, user: CurrentUser, *, fmt: ReportFormat = "json"
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        await require_role(group_id, _FULL_REPORT_ROLES, user, self.session)
        group = await self._get_group(group_id)
        cal = await self._user_calendar(user.user_id)
        coll = await self._build_collection_data(group, round_id=None, calendar=cal)
        outstanding_rows: list[dict[str, Any]] = []
        tot_out = ZERO
        for r in coll.rows:
            due = Decimal(str(r["total_due"]))
            paid = Decimal(str(r["verified_amount"]))
            if r["status"] == "open" and paid < due:
                rem = quantize_money(due - paid)
                tot_out = quantize_money(tot_out + rem)
                outstanding_rows.append({**r, "outstanding": format_money(rem)})
        report = ReportPayloadResponse(
            report_type="outstanding",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=[
                "round_no",
                "member_no",
                "member_name",
                "due_on",
                "total_due",
                "verified_amount",
                "outstanding",
            ],
            rows=outstanding_rows,
            summary={"total_outstanding": format_money(tot_out)},
        )
        return await self._dispatch_format(report=report, fmt=fmt, user_id=user.user_id, params={})

    async def get_payouts_report(
        self, group_id: uuid.UUID, user: CurrentUser, *, fmt: ReportFormat = "json"
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        await require_role(group_id, _FULL_REPORT_ROLES, user, self.session)
        group = await self._get_group(group_id)
        cal = await self._user_calendar(user.user_id)
        rounds = {
            r.id: r
            for r in (await self.session.execute(select(Round).where(Round.group_id == group_id)))
            .scalars()
            .all()
        }
        members = {
            m.id: m
            for m in (
                await self.session.execute(
                    select(Membership).where(Membership.group_id == group_id)
                )
            )
            .scalars()
            .all()
        }
        payouts = list(
            (
                await self.session.execute(
                    select(Payout)
                    .where(Payout.group_id == group_id)
                    .order_by(Payout.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        rows: list[dict[str, Any]] = []
        tot_net = ZERO
        for p in payouts:
            rnd = rounds.get(p.round_id)
            rec = members.get(p.recipient_membership_id)
            if p.status == "completed":
                tot_net = quantize_money(tot_net + p.net_amount)
            rows.append(
                {
                    "round_no": rnd.round_no if rnd else 0,
                    "recipient": rec.display_name if rec else "",
                    "status": p.status,
                    "gross": format_money(p.gross_amount),
                    "deduction": format_money(p.deduction_amount),
                    "net": format_money(p.net_amount),
                    "paid_on": _format_date_pref(p.paid_on, cal),
                }
            )
        report = ReportPayloadResponse(
            report_type="payouts",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=["round_no", "recipient", "status", "gross", "deduction", "net", "paid_on"],
            rows=rows,
            summary={"total_completed_net": format_money(tot_net)},
        )
        return await self._dispatch_format(report=report, fmt=fmt, user_id=user.user_id, params={})

    async def get_cashbook_report(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        fmt: ReportFormat = "json",
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        _validate_date_range(date_from, date_to)
        await require_role(group_id, _FULL_REPORT_ROLES, user, self.session)
        group = await self._get_group(group_id)
        cal = await self._user_calendar(user.user_id)

        stmt = select(LedgerEntry).where(LedgerEntry.group_id == group_id)
        if date_from:
            stmt = stmt.where(LedgerEntry.occurred_on >= date_from)
        if date_to:
            stmt = stmt.where(LedgerEntry.occurred_on <= date_to)
        stmt = stmt.order_by(LedgerEntry.entry_no.asc())
        entries = list((await self.session.execute(stmt)).scalars().all())

        running = ZERO
        tot_in = ZERO
        tot_out = ZERO
        rows: list[dict[str, Any]] = []
        for e in entries:
            if e.direction == "in":
                tot_in = quantize_money(tot_in + e.amount)
                running = quantize_money(running + e.amount)
            else:
                tot_out = quantize_money(tot_out + e.amount)
                running = quantize_money(running - e.amount)
            rows.append(
                {
                    "entry_no": e.entry_no,
                    "occurred_on": _format_date_pref(e.occurred_on, cal),
                    "type": e.type,
                    "direction": e.direction,
                    "method": e.method,
                    "amount": format_money(e.amount),
                    "running_balance": format_money(running),
                    "reference": e.reference or "",
                }
            )
        report = ReportPayloadResponse(
            report_type="cashbook",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=[
                "entry_no",
                "occurred_on",
                "type",
                "direction",
                "method",
                "amount",
                "running_balance",
                "reference",
            ],
            rows=rows,
            summary={
                "total_in": format_money(tot_in),
                "total_out": format_money(tot_out),
                "net_balance": format_money(running),
            },
        )
        return await self._dispatch_format(
            report=report,
            fmt=fmt,
            user_id=user.user_id,
            params={
                "from": date_from.isoformat() if date_from else None,
                "to": date_to.isoformat() if date_to else None,
            },
        )

    async def get_punctuality_report(
        self, group_id: uuid.UUID, user: CurrentUser, *, fmt: ReportFormat = "json"
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        await require_role(group_id, _FULL_REPORT_ROLES, user, self.session)
        group = await self._get_group(group_id)
        members = list(
            (
                await self.session.execute(
                    select(Membership)
                    .where(Membership.group_id == group_id)
                    .order_by(Membership.member_no.asc())
                )
            )
            .scalars()
            .all()
        )
        obs = list(
            (await self.session.execute(select(Obligation).where(Obligation.group_id == group_id)))
            .scalars()
            .all()
        )
        attended = list(
            (
                await self.session.execute(
                    select(MeetingAttendance).where(MeetingAttendance.status == "present")
                )
            )
            .scalars()
            .all()
        )
        votes = list((await self.session.execute(select(Vote))).scalars().all())
        att_counts: dict[uuid.UUID, int] = {}
        for a in attended:
            att_counts[a.membership_id] = att_counts.get(a.membership_id, 0) + 1
        vote_counts: dict[uuid.UUID, int] = {}
        for v in votes:
            vote_counts[v.membership_id] = vote_counts.get(v.membership_id, 0) + 1

        by_member: dict[uuid.UUID, list[Obligation]] = {}
        for ob in obs:
            by_member.setdefault(ob.membership_id, []).append(ob)

        rows: list[dict[str, Any]] = []
        for m in members:
            m_obs = by_member.get(m.id, [])
            on_time = 0
            late = 0
            overdue = 0
            for o in m_obs:
                if o.status == "paid" and o.paid_at is not None:
                    paid_day = o.paid_at.astimezone(UTC).date()
                    if paid_day <= o.due_on:
                        on_time += 1
                    else:
                        late += 1
                elif o.status == "open":
                    overdue += 1
            total = len(m_obs)
            rate = f"{(on_time / total * 100):.1f}%" if total > 0 else "100.0%"
            rows.append(
                {
                    "member_no": m.member_no,
                    "member_name": m.display_name,
                    "total_obligations": total,
                    "on_time": on_time,
                    "late": late,
                    "open_overdue": overdue,
                    "punctuality_rate": rate,
                    "participation": att_counts.get(m.id, 0) + vote_counts.get(m.id, 0),
                }
            )
        report = ReportPayloadResponse(
            report_type="punctuality",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=[
                "member_no",
                "member_name",
                "total_obligations",
                "on_time",
                "late",
                "open_overdue",
                "punctuality_rate",
                "participation",
            ],
            rows=rows,
        )
        return await self._dispatch_format(report=report, fmt=fmt, user_id=user.user_id, params={})

    async def get_round_report(
        self,
        group_id: uuid.UUID,
        round_no: int,
        user: CurrentUser,
        *,
        fmt: ReportFormat = "json",
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        await require_role(group_id, _FULL_REPORT_ROLES, user, self.session)
        rnd = (
            await self.session.execute(
                select(Round).where(Round.group_id == group_id, Round.round_no == round_no)
            )
        ).scalar_one_or_none()
        if rnd is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return await self.get_collection_report(group_id, user, round_id=rnd.id, fmt=fmt)

    async def get_settlement_report(
        self, group_id: uuid.UUID, user: CurrentUser, *, fmt: ReportFormat = "json"
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        await require_role(group_id, _FULL_REPORT_ROLES, user, self.session)
        group = await self._get_group(group_id)
        entries = list(
            (
                await self.session.execute(
                    select(LedgerEntry).where(LedgerEntry.group_id == group_id)
                )
            )
            .scalars()
            .all()
        )
        totals: dict[str, Decimal] = {}
        net_bal = ZERO
        for e in entries:
            key = f"{e.type}:{e.direction}"
            totals[key] = quantize_money(totals.get(key, ZERO) + e.amount)
            if e.direction == "in":
                net_bal = quantize_money(net_bal + e.amount)
            else:
                net_bal = quantize_money(net_bal - e.amount)

        rows = [
            {
                "category": k.split(":")[0],
                "direction": k.split(":")[1],
                "total_amount": format_money(v),
            }
            for k, v in sorted(totals.items())
        ]
        report = ReportPayloadResponse(
            report_type="settlement",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=["category", "direction", "total_amount"],
            rows=rows,
            summary={"closing_ledger_balance": format_money(net_bal)},
        )
        return await self._dispatch_format(report=report, fmt=fmt, user_id=user.user_id, params={})

    async def get_member_statement(
        self,
        member_id: uuid.UUID,
        user: CurrentUser,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
        fmt: ReportFormat = "json",
    ) -> ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str]:
        _validate_date_range(date_from, date_to)
        member = (
            await self.session.execute(select(Membership).where(Membership.id == member_id))
        ).scalar_one_or_none()
        if member is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx: MemberContext = await require_member(member.group_id, user, self.session)
        if ctx.role not in _FULL_REPORT_ROLES and ctx.membership_id != member.id:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)

        group = await self._get_group(member.group_id)
        cal = await self._user_calendar(user.user_id)
        stmt = select(LedgerEntry).where(
            LedgerEntry.group_id == member.group_id,
            LedgerEntry.membership_id == member.id,
        )
        if date_from:
            stmt = stmt.where(LedgerEntry.occurred_on >= date_from)
        if date_to:
            stmt = stmt.where(LedgerEntry.occurred_on <= date_to)
        stmt = stmt.order_by(LedgerEntry.entry_no.asc())
        entries = list((await self.session.execute(stmt)).scalars().all())

        running = ZERO
        rows: list[dict[str, Any]] = []
        for e in entries:
            if e.direction == "in":
                running = quantize_money(running + e.amount)
            else:
                running = quantize_money(running - e.amount)
            rows.append(
                {
                    "entry_no": e.entry_no,
                    "occurred_on": _format_date_pref(e.occurred_on, cal),
                    "type": e.type,
                    "direction": e.direction,
                    "amount": format_money(e.amount),
                    "running_net": format_money(running),
                }
            )
        report = ReportPayloadResponse(
            report_type="member_statement",
            group_id=group.id,
            group_name=f"{group.name} — #{member.member_no} {member.display_name}",
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=["entry_no", "occurred_on", "type", "direction", "amount", "running_net"],
            rows=rows,
            summary={"net_contributions_minus_payouts": format_money(running)},
        )
        return await self._dispatch_format(
            report=report,
            fmt=fmt,
            user_id=user.user_id,
            params={"member_id": str(member.id)},
        )

    async def get_report_job(self, job_id: uuid.UUID, user: CurrentUser) -> ReportJobResponse:
        job = (
            await self.session.execute(select(ReportJob).where(ReportJob.id == job_id))
        ).scalar_one_or_none()
        if job is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(job.group_id, user, self.session)
        if ctx.role not in _FULL_REPORT_ROLES and job.requested_by != user.user_id:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)

        download_url: str | None = None
        if job.document_id is not None:
            doc = (
                await self.session.execute(select(Document).where(Document.id == job.document_id))
            ).scalar_one_or_none()
            if doc is not None:
                download_url = await self.documents.storage.create_signed_url(
                    DOCUMENTS_BUCKET, doc.storage_path, expires_in=60
                )

        return ReportJobResponse(
            id=job.id,
            group_id=job.group_id,
            requested_by=job.requested_by,
            type=job.type,
            params=job.params,
            format=cast(ReportFormat, job.format),
            status=cast(ReportJobStatus, job.status),
            document_id=job.document_id,
            download_url=download_url,
            error=job.error,
            created_at=job.created_at,
            finished_at=job.finished_at,
        )


async def generate_report_job(
    session: AsyncSession,
    job_id: uuid.UUID,
    clock: Clock,
    documents: DocumentService,
) -> ReportJob:
    """Worker executor for queued large async reports (>2,000 rows)."""
    job = (
        await session.execute(select(ReportJob).where(ReportJob.id == job_id).with_for_update())
    ).scalar_one_or_none()
    if job is None:
        raise AppError(ErrorCode.NOT_FOUND)

    job.status = "running"
    svc = ReportService(session, clock, documents)
    group = await svc._get_group(job.group_id)
    cal = await svc._user_calendar(job.requested_by)

    report = await svc._build_collection_data(group, round_id=None, calendar=cal)
    report.report_type = job.type
    data = render_report_pdf(report) if job.format == "pdf" else render_report_xlsx(report)
    mime = (
        "application/pdf"
        if job.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    doc = await documents.store_generated_document(
        group_id=job.group_id,
        uploaded_by=job.requested_by,
        kind="report",
        filename=f"{job.type}-{job.id}.{job.format}",
        content=data,
        mime=mime,
    )
    job.document_id = doc.id
    job.status = "completed"
    job.finished_at = clock.now()
    await session.flush()
    return job

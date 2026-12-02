"""Background worker jobs via Procrastinate (D02 §6, D03 B12, D06 §13).

Exposes:
- Standalone async ``run_*`` job functions taking ``(session, clock, ...)`` so both
  the Procrastinate worker tasks and unit/integration tests invoke the exact same logic.
- Default ``worker_app`` (using ``InMemoryConnector`` at import time so importing never requires
  live Postgres) plus ``create_cli_app()`` configured with ``PsycopgConnector`` from
  ``DATABASE_URL`` and ``REPORT_WORKER_CONCURRENCY`` for worker runtime execution.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import procrastinate
from procrastinate.testing import InMemoryConnector
from sqlalchemy import delete, func, or_, select

from app.core.clock import Clock, SystemClock, today_in
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.money import ZERO, format_money, quantize_money
from app.models.communication import Meeting
from app.models.group import Group, GroupSettings
from app.models.idempotency import IdempotencyKey
from app.models.membership import Membership
from app.models.notification import Notification, NotificationDelivery
from app.models.payment import Payment
from app.models.poll import Poll
from app.models.report import ReportJob
from app.models.round import Obligation, Round
from app.models.user import DeviceToken
from app.modules.approvals.service import ApprovalService, expire_pending_approvals
from app.modules.documents.service import DocumentService, cleanup_unlinked_documents
from app.modules.documents.storage import StorageBackend, get_storage_backend
from app.modules.governance.service import close_due_polls
from app.modules.ledger.service import LedgerService
from app.modules.notifications.gateways import (
    PushGateway,
    SmsGateway,
    StubPushGateway,
    StubSmsGateway,
)
from app.modules.notifications.service import NotificationService
from app.modules.penalties.service import PenaltyService
from app.modules.reports.service import generate_report_job
from app.modules.rounds.service import RoundService

logger = logging.getLogger(__name__)


async def run_open_due_rounds(session: Any, clock: Clock) -> dict[str, int]:
    """Job 1: open scheduled rounds whose ``opens_on <= today`` in group time zone."""
    opened = await RoundService(session, None, clock).open_due_rounds()
    res = {"opened": len(opened)}
    logger.info("worker.open_due_rounds", extra=res)
    return res


async def run_apply_penalties(session: Any, clock: Clock) -> dict[str, int]:
    """Job 2: apply once or recurring weekly penalties to overdue open obligations."""
    res = await PenaltyService(session, clock, ApprovalService(session, clock)).apply_penalties()
    out = {"applied": res.applied_count}
    logger.info("worker.apply_penalties", extra=out)
    return out


async def run_send_reminders(
    session: Any,
    clock: Clock,
    *,
    ignore_time_window: bool = False,
) -> dict[str, int]:
    """Job 3: send due reminders at/after 09:00 local time and 3-day upcoming payout notices."""
    groups = list(
        (await session.execute(select(Group).where(Group.status == "active"))).scalars().all()
    )
    notif = NotificationService(session, clock)
    sent = 0
    now = clock.now()

    for group in groups:
        tz = ZoneInfo(group.timezone)
        local_now = now.astimezone(tz)
        if not ignore_time_window and local_now.hour < 9:
            continue
        today = local_now.date()

        gs = (
            await session.execute(select(GroupSettings).where(GroupSettings.group_id == group.id))
        ).scalar_one_or_none()
        reminder_days = gs.reminder_days if gs else [3, 1, 0]

        ob_rows = (
            await session.execute(
                select(Obligation, Membership.user_id)
                .join(Membership, Membership.id == Obligation.membership_id)
                .where(
                    Obligation.group_id == group.id,
                    Obligation.status == "open",
                    Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
                    Membership.status == "active",
                    Membership.user_id.is_not(None),
                )
            )
        ).all()

        for ob, user_id in ob_rows:
            if user_id is None:
                continue
            days_left = (ob.due_on - today).days
            if days_left not in reminder_days:
                continue
            due_amt = quantize_money(ob.base_amount + ob.penalty_amount - ob.verified_amount)
            created = await notif.emit(
                user_id=user_id,
                group_id=group.id,
                category="contribution_reminder",
                event_type="contribution.reminder",
                template_key="contribution.reminder",
                params={
                    "group_name": group.name,
                    "due_amount": format_money(due_amt),
                    "currency": group.currency,
                    "due_on": ob.due_on.isoformat(),
                    "days_left": days_left,
                },
                dedupe_key=f"reminder:{ob.id}:{days_left}",
            )
            if created is not None:
                sent += 1

        # Upcoming payout notification 3 days before due date
        upcoming_rounds = list(
            (
                await session.execute(
                    select(Round).where(
                        Round.group_id == group.id,
                        Round.status.in_(["open", "scheduled"]),
                        Round.recipient_membership_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        member_uids = [
            uid
            for uid in (
                await session.execute(
                    select(Membership.user_id).where(
                        Membership.group_id == group.id,
                        Membership.status == "active",
                        Membership.user_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
            if uid is not None
        ]
        for rnd in upcoming_rounds:
            days_to_payout = (rnd.due_on - today).days
            if 0 <= days_to_payout <= 3:
                for uid in member_uids:
                    created = await notif.emit(
                        user_id=uid,
                        group_id=group.id,
                        category="payout",
                        event_type="payout.upcoming",
                        template_key="payout.upcoming",
                        params={
                            "group_name": group.name,
                            "round_no": rnd.round_no,
                            "due_on": rnd.due_on.isoformat(),
                        },
                        dedupe_key=f"payout_upcoming:{rnd.id}:{uid}",
                    )
                    if created is not None:
                        sent += 1

    out = {"emitted": sent}
    logger.info("worker.send_reminders", extra=out)
    return out


async def run_mark_overdue_notifications(session: Any, clock: Clock) -> dict[str, int]:
    """Job 4: emit overdue notifications once after grace ends, then weekly."""
    groups = list(
        (await session.execute(select(Group).where(Group.status == "active"))).scalars().all()
    )
    notif = NotificationService(session, clock)
    emitted = 0

    for group in groups:
        today = today_in(clock, group.timezone)
        ob_rows = (
            await session.execute(
                select(Obligation, Membership.user_id)
                .join(Membership, Membership.id == Obligation.membership_id)
                .where(
                    Obligation.group_id == group.id,
                    Obligation.status == "open",
                    Obligation.grace_ends_on < today,
                    Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
                    Membership.status == "active",
                    Membership.user_id.is_not(None),
                )
            )
        ).all()
        for ob, user_id in ob_rows:
            if user_id is None:
                continue
            days_past = (today - ob.grace_ends_on).days
            week_idx = max(0, (days_past - 1) // 7)
            due_amt = quantize_money(ob.base_amount + ob.penalty_amount - ob.verified_amount)
            created = await notif.emit(
                user_id=user_id,
                group_id=group.id,
                category="contribution_overdue",
                event_type="contribution.overdue",
                template_key="contribution.overdue",
                params={
                    "group_name": group.name,
                    "due_amount": format_money(due_amt),
                    "currency": group.currency,
                    "days_past_grace": days_past,
                },
                dedupe_key=f"overdue:{ob.id}:w{week_idx}",
            )
            if created is not None:
                emitted += 1

    out = {"emitted": emitted}
    logger.info("worker.mark_overdue_notifications", extra=out)
    return out


async def run_close_polls(session: Any, clock: Clock) -> dict[str, int]:
    """Job 5: warn closing soon and finalize due open polls."""
    now = clock.now()
    soon_cutoff = now + timedelta(hours=24)
    soon_polls = list(
        (
            await session.execute(
                select(Poll).where(
                    Poll.status == "open",
                    Poll.closes_at > now,
                    Poll.closes_at <= soon_cutoff,
                )
            )
        )
        .scalars()
        .all()
    )
    notif = NotificationService(session, clock)
    warned = 0
    for poll in soon_polls:
        uids = [
            uid
            for uid in (
                await session.execute(
                    select(Membership.user_id).where(
                        Membership.group_id == poll.group_id,
                        Membership.status == "active",
                        Membership.user_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
            if uid is not None
        ]
        for uid in uids:
            created = await notif.emit(
                user_id=uid,
                group_id=poll.group_id,
                category="governance",
                event_type="poll.closing_soon",
                template_key="notif.poll.closing_soon",
                params={"title": poll.title},
                dedupe_key=f"poll_closing_soon:{poll.id}:{uid}",
            )
            if created is not None:
                warned += 1

    closed = await close_due_polls(session, clock)
    out = {"closed": closed, "warned": warned}
    logger.info("worker.close_polls", extra=out)
    return out


async def run_expire_approvals(session: Any, clock: Clock) -> dict[str, int]:
    """Job 6: expire pending approval requests past expires_at."""
    expired = await expire_pending_approvals(session, clock)
    out = {"expired": expired}
    logger.info("worker.expire_approvals", extra=out)
    return out


async def run_send_meeting_reminders(session: Any, clock: Clock) -> dict[str, int]:
    """Job 7: emit 24h and 1h meeting reminders before scheduled_at."""
    now = clock.now()
    max_window = now + timedelta(hours=24)
    meetings = list(
        (
            await session.execute(
                select(Meeting).where(
                    Meeting.status == "scheduled",
                    Meeting.scheduled_at > now,
                    Meeting.scheduled_at <= max_window,
                )
            )
        )
        .scalars()
        .all()
    )
    notif = NotificationService(session, clock)
    emitted = 0
    for m in meetings:
        delta = m.scheduled_at - now
        buckets: list[str] = ["24h"]
        if delta <= timedelta(hours=1):
            buckets.append("1h")
        uids = [
            uid
            for uid in (
                await session.execute(
                    select(Membership.user_id).where(
                        Membership.group_id == m.group_id,
                        Membership.status == "active",
                        Membership.user_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
            if uid is not None
        ]
        for bucket in buckets:
            for uid in uids:
                created = await notif.emit(
                    user_id=uid,
                    group_id=m.group_id,
                    category="communication",
                    event_type="meeting.reminder",
                    template_key="notif.meeting.reminder",
                    params={
                        "title": m.title,
                        "scheduled_at": m.scheduled_at.isoformat(),
                        "window": bucket,
                    },
                    dedupe_key=f"meeting_rem_{bucket}:{m.id}:{uid}",
                )
                if created is not None:
                    emitted += 1

    out = {"emitted": emitted}
    logger.info("worker.send_meeting_reminders", extra=out)
    return out


async def run_deliver_notifications(
    session: Any,
    clock: Clock,
    *,
    push_gateway: PushGateway | None = None,
    sms_gateway: SmsGateway | None = None,
) -> dict[str, int]:
    """Job 8: deliver pending push/sms notification deliveries with retry backoff."""
    res = await NotificationService(session, clock).deliver_pending(
        push_gateway=push_gateway or StubPushGateway(),
        sms_gateway=sms_gateway or StubSmsGateway(),
    )
    logger.info("worker.deliver_notifications", extra=res)
    return res


async def run_cleanup_uploads(
    session: Any, clock: Clock, *, storage: StorageBackend | None = None
) -> dict[str, int]:
    """Job 9: purge unlinked evidence uploads older than 24h."""
    cleaned = await cleanup_unlinked_documents(session, storage or get_storage_backend(), clock)
    out = {"cleaned": cleaned}
    logger.info("worker.cleanup_uploads", extra=out)
    return out


async def run_cleanup_old_data(
    session: Any, clock: Clock, *, storage: StorageBackend | None = None
) -> dict[str, int]:
    """Job 10: apply retention rules (D06 §13)."""
    now = clock.now()
    idem_cutoff = now - timedelta(hours=48)
    del_idem = await session.execute(
        delete(IdempotencyKey).where(
            or_(
                IdempotencyKey.expires_at < now,
                IdempotencyKey.created_at < idem_cutoff,
            )
        )
    )
    delivery_cutoff = now - timedelta(days=90)
    old_notif_ids_sq = select(Notification.id).where(Notification.created_at < delivery_cutoff)
    del_deliveries = await session.execute(
        delete(NotificationDelivery).where(
            NotificationDelivery.notification_id.in_(old_notif_ids_sq)
        )
    )
    notif_cutoff = now - timedelta(days=180)
    del_notifs = await session.execute(
        delete(Notification).where(Notification.created_at < notif_cutoff)
    )
    token_cutoff = now - timedelta(days=90)
    del_tokens = await session.execute(
        delete(DeviceToken).where(
            func.coalesce(DeviceToken.last_seen_at, DeviceToken.created_at) < token_cutoff
        )
    )
    report_cutoff = now - timedelta(days=30)
    del_reports = await session.execute(
        delete(ReportJob).where(ReportJob.created_at < report_cutoff)
    )
    orphan_cnt = await cleanup_unlinked_documents(
        session, storage or get_storage_backend(), clock, older_than_hours=24 * 7
    )
    out = {
        "idempotency_keys": int(getattr(del_idem, "rowcount", 0) or 0),
        "deliveries": int(getattr(del_deliveries, "rowcount", 0) or 0),
        "notifications": int(getattr(del_notifs, "rowcount", 0) or 0),
        "device_tokens": int(getattr(del_tokens, "rowcount", 0) or 0),
        "report_jobs": int(getattr(del_reports, "rowcount", 0) or 0),
        "orphaned_uploads": orphan_cnt,
    }
    logger.info("worker.cleanup_old_data", extra=out)
    return out


async def run_verify_ledger_chain(session: Any, clock: Clock) -> dict[str, Any]:
    """Job 11: verify hash chain integrity on every group ledger."""
    group_ids = list((await session.execute(select(Group.id))).scalars().all())
    ledger = LedgerService(session, clock)
    invalid: list[str] = []
    for gid in group_ids:
        chk = await ledger.verify_chain(gid)
        if not chk.valid:
            invalid.append(str(gid))
    out: dict[str, Any] = {"groups_checked": len(group_ids), "invalid_groups": invalid}
    if invalid:
        logger.error("worker.verify_ledger_chain.mismatch", extra=out)
    else:
        logger.info("worker.verify_ledger_chain", extra=out)
    return out


async def run_verify_obligation_sums(session: Any, clock: Clock) -> dict[str, Any]:
    """Job 12: verify every obligation's ``verified_amount`` equals verified payments sum."""
    _ = clock
    obs = list((await session.execute(select(Obligation))).scalars().all())
    pay_rows = (
        await session.execute(
            select(Payment.obligation_id, func.coalesce(func.sum(Payment.amount), ZERO))
            .where(Payment.status == "verified")
            .group_by(Payment.obligation_id)
        )
    ).all()
    paid_map: dict[uuid.UUID, Decimal] = {
        ob_id: quantize_money(Decimal(str(tot))) for ob_id, tot in pay_rows
    }
    mismatched: list[str] = []
    for ob in obs:
        expected = paid_map.get(ob.id, ZERO)
        if quantize_money(ob.verified_amount) != expected:
            mismatched.append(str(ob.id))
    out: dict[str, Any] = {"obligations_checked": len(obs), "mismatched_obligations": mismatched}
    if mismatched:
        logger.error("worker.verify_obligation_sums.mismatch", extra=out)
    else:
        logger.info("worker.verify_obligation_sums", extra=out)
    return out


async def run_generate_report_job(
    session: Any,
    clock: Clock,
    job_id: uuid.UUID,
    *,
    documents: DocumentService | None = None,
) -> dict[str, str]:
    """Job 13: execute a queued large async report export job."""
    docs = documents or DocumentService(session, get_storage_backend(), clock)
    job = await generate_report_job(session, job_id, clock, docs)
    out = {"job_id": str(job.id), "status": job.status}
    logger.info("worker.generate_report_job", extra=out)
    return out


# In-memory app at import time; CLI worker swaps in PsycopgConnector via create_cli_app().
worker_app = procrastinate.App(connector=InMemoryConnector())


def _register_tasks(app: procrastinate.App) -> None:
    @app.periodic(cron="*/5 * * * *")
    @app.task(name="open_due_rounds")
    async def _t_open_due_rounds(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_open_due_rounds(session, SystemClock())

    @app.periodic(cron="15 * * * *")
    @app.task(name="apply_penalties")
    async def _t_apply_penalties(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_apply_penalties(session, SystemClock())

    @app.periodic(cron="0 * * * *")
    @app.task(name="send_reminders")
    async def _t_send_reminders(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_send_reminders(session, SystemClock())

    @app.periodic(cron="30 * * * *")
    @app.task(name="mark_overdue_notifications")
    async def _t_mark_overdue(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_mark_overdue_notifications(session, SystemClock())

    @app.periodic(cron="*/5 * * * *")
    @app.task(name="close_polls")
    async def _t_close_polls(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_close_polls(session, SystemClock())

    @app.periodic(cron="*/10 * * * *")
    @app.task(name="expire_approvals")
    async def _t_expire_approvals(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_expire_approvals(session, SystemClock())

    @app.periodic(cron="*/15 * * * *")
    @app.task(name="send_meeting_reminders")
    async def _t_meeting_reminders(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_send_meeting_reminders(session, SystemClock())

    @app.periodic(cron="* * * * *")
    @app.task(name="deliver_notifications")
    async def _t_deliver_notifications(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_deliver_notifications(session, SystemClock())

    @app.periodic(cron="0 * * * *")
    @app.task(name="cleanup_uploads")
    async def _t_cleanup_uploads(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_cleanup_uploads(session, SystemClock())

    @app.periodic(cron="0 3 * * *")
    @app.task(name="cleanup_old_data")
    async def _t_cleanup_old_data(_timestamp: int) -> dict[str, int]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_cleanup_old_data(session, SystemClock())

    @app.periodic(cron="0 2 * * *")
    @app.task(name="verify_ledger_chain")
    async def _t_verify_ledger_chain(_timestamp: int) -> dict[str, Any]:
        async with get_sessionmaker()() as session:
            return await run_verify_ledger_chain(session, SystemClock())

    @app.periodic(cron="30 2 * * *")
    @app.task(name="verify_obligation_sums")
    async def _t_verify_obligation_sums(_timestamp: int) -> dict[str, Any]:
        async with get_sessionmaker()() as session:
            return await run_verify_obligation_sums(session, SystemClock())

    @app.task(name="generate_report_job")
    async def _t_generate_report_job(job_id: str) -> dict[str, str]:
        async with get_sessionmaker()() as session, session.begin():
            return await run_generate_report_job(session, SystemClock(), uuid.UUID(job_id))


_register_tasks(worker_app)


def create_cli_app() -> procrastinate.App:
    """Create a Postgres-backed Procrastinate App using direct DB URL & worker concurrency."""
    settings = get_settings()
    cli_app = procrastinate.App(
        connector=procrastinate.PsycopgConnector(conninfo=settings.database_url_direct),
        worker_defaults={"concurrency": settings.report_worker_concurrency},
    )
    _register_tasks(cli_app)
    return cli_app


if __name__ == "__main__":
    create_cli_app().run_worker()

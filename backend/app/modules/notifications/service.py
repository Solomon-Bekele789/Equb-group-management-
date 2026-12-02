"""Service layer for Notifications B12 (D03 B12, D06 §6)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import CurrentUser
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.group import GroupSettings
from app.models.notification import Notification, NotificationDelivery
from app.models.user import DeviceToken, NotificationPreference, User
from app.modules.notifications.gateways import (
    PushGateway,
    SmsGateway,
    render_notification_text,
)
from app.modules.notifications.schemas import NotificationResponse, UnreadCountResponse

SMS_ELIGIBLE_CATEGORIES = {"contribution_reminder", "contribution_overdue", "payout"}
MAX_DELIVERY_ATTEMPTS = 5


def _to_response(n: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=n.id,
        user_id=n.user_id,
        group_id=n.group_id,
        category=n.category,
        type=n.type,
        template_key=n.template_key,
        params=n.params,
        read_at=n.read_at,
        created_at=n.created_at,
    )


class NotificationService:
    def __init__(self, session: AsyncSession, clock: Clock) -> None:
        self.session = session
        self.clock = clock

    async def emit(
        self,
        *,
        user_id: uuid.UUID,
        group_id: uuid.UUID | None,
        category: str,
        event_type: str,
        template_key: str,
        params: dict[str, Any] | None = None,
        dedupe_key: str | None = None,
    ) -> Notification | None:
        """Create an in-app notification & queued deliveries respecting prefs & dedupe."""
        if dedupe_key is not None:
            existing = (
                await self.session.execute(
                    select(Notification.id).where(
                        Notification.user_id == user_id,
                        Notification.dedupe_key == dedupe_key,
                    )
                )
            ).first()
            if existing is not None:
                return None

        user = (
            await self.session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None or user.disabled_at is not None:
            return None

        pref = (
            await self.session.execute(
                select(NotificationPreference).where(
                    NotificationPreference.user_id == user_id,
                    NotificationPreference.category == category,
                )
            )
        ).scalar_one_or_none()
        allow_in_app = pref.in_app if pref is not None else True
        allow_push = pref.push if pref is not None else True
        allow_sms = pref.sms if pref is not None else False

        group_sms = False
        if group_id is not None:
            gs = (
                await self.session.execute(
                    select(GroupSettings).where(GroupSettings.group_id == group_id)
                )
            ).scalar_one_or_none()
            group_sms = bool(gs.sms_enabled) if gs is not None else False

        now = self.clock.now()
        notif = Notification(
            id=uuid.uuid4(),
            user_id=user_id,
            group_id=group_id,
            category=category,
            type=event_type,
            template_key=template_key,
            params=params or {},
            dedupe_key=dedupe_key,
            created_at=now,
        )
        self.session.add(notif)
        await self.session.flush()

        if allow_in_app:
            self.session.add(
                NotificationDelivery(
                    id=uuid.uuid4(),
                    notification_id=notif.id,
                    channel="in_app",
                    status="sent",
                    attempts=1,
                    sent_at=now,
                )
            )
        if allow_push:
            self.session.add(
                NotificationDelivery(
                    id=uuid.uuid4(),
                    notification_id=notif.id,
                    channel="push",
                    status="pending",
                    attempts=0,
                    next_attempt_at=now,
                )
            )
        if allow_sms and group_sms and category in SMS_ELIGIBLE_CATEGORIES and bool(user.phone):
            self.session.add(
                NotificationDelivery(
                    id=uuid.uuid4(),
                    notification_id=notif.id,
                    channel="sms",
                    status="pending",
                    attempts=0,
                    next_attempt_at=now,
                )
            )

        await self.session.flush()
        return notif

    async def deliver_pending(
        self,
        *,
        push_gateway: PushGateway,
        sms_gateway: SmsGateway,
        limit: int = 100,
    ) -> dict[str, int]:
        """Dispatch due pending push and SMS deliveries with exponential retry backoff."""
        now = self.clock.now()
        due = list(
            (
                await self.session.execute(
                    select(NotificationDelivery)
                    .where(
                        NotificationDelivery.status == "pending",
                        or_(
                            NotificationDelivery.next_attempt_at.is_(None),
                            NotificationDelivery.next_attempt_at <= now,
                        ),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        sent_count = 0
        failed_count = 0

        for d in due:
            notif = (
                await self.session.execute(
                    select(Notification).where(Notification.id == d.notification_id)
                )
            ).scalar_one_or_none()
            if notif is None:
                d.status = "skipped"
                continue
            user = (
                await self.session.execute(select(User).where(User.id == notif.user_id))
            ).scalar_one_or_none()
            if user is None:
                d.status = "skipped"
                continue

            text_body = render_notification_text(notif.template_key, notif.params, user.language)
            try:
                if d.channel == "push":
                    tokens = list(
                        (
                            await self.session.execute(
                                select(DeviceToken.token).where(
                                    DeviceToken.user_id == user.id,
                                    DeviceToken.revoked_at.is_(None),
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    if not tokens:
                        d.status = "skipped"
                        continue
                    refs = [
                        await push_gateway.send_push(
                            tok,
                            title="Equb",
                            body=text_body,
                            data={"notification_id": str(notif.id), "type": notif.type},
                        )
                        for tok in tokens
                    ]
                    d.provider_ref = refs[-1]
                elif d.channel == "sms":
                    if not user.phone:
                        d.status = "skipped"
                        continue
                    d.provider_ref = await sms_gateway.send_sms(user.phone, message=text_body)
                else:
                    d.status = "sent"
                d.status = "sent"
                d.attempts += 1
                d.sent_at = now
                sent_count += 1
            except Exception as exc:
                d.attempts += 1
                d.last_error = str(exc)[:300]
                if d.attempts >= MAX_DELIVERY_ATTEMPTS:
                    d.status = "failed"
                    failed_count += 1
                else:
                    backoff_min = 4 ** (d.attempts - 1)
                    d.next_attempt_at = now + timedelta(minutes=backoff_min)

        await self.session.flush()
        return {"sent": sent_count, "failed": failed_count}

    async def list_my_notifications(
        self,
        user: CurrentUser,
        *,
        page: PageParams,
        unread_only: bool = False,
        group_id: uuid.UUID | None = None,
    ) -> Page[NotificationResponse]:
        stmt = select(Notification).where(Notification.user_id == user.user_id)
        if unread_only:
            stmt = stmt.where(Notification.read_at.is_(None))
        if group_id is not None:
            stmt = stmt.where(Notification.group_id == group_id)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Notification.created_at < c_created,
                    and_(Notification.created_at == c_created, Notification.id < c_id),
                )
            )
        stmt = stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(
            page.limit + 1
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        return build_page(
            [_to_response(n) for n in rows],
            page.limit,
            lambda n: (n.created_at.isoformat(), str(n.id)),
        )

    async def unread_count(self, user: CurrentUser) -> UnreadCountResponse:
        cnt = int(
            (
                await self.session.execute(
                    select(func.count(Notification.id)).where(
                        Notification.user_id == user.user_id,
                        Notification.read_at.is_(None),
                    )
                )
            ).scalar_one()
        )
        return UnreadCountResponse(unread_count=cnt)

    async def mark_read(
        self, notification_id: uuid.UUID, user: CurrentUser
    ) -> NotificationResponse:
        notif = (
            await self.session.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.user_id == user.user_id,
                )
            )
        ).scalar_one_or_none()
        if notif is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if notif.read_at is None:
            notif.read_at = self.clock.now()
            await self.session.flush()
        return _to_response(notif)

    async def mark_all_read(self, user: CurrentUser) -> UnreadCountResponse:
        now = self.clock.now()
        await self.session.execute(
            update(Notification)
            .where(Notification.user_id == user.user_id, Notification.read_at.is_(None))
            .values(read_at=now)
        )
        await self.session.flush()
        return UnreadCountResponse(unread_count=0)

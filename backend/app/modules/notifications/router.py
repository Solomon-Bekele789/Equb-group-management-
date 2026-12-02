"""API router for Notifications module B12 (D03 B12)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.pagination import Page, PageParamsDep
from app.modules.notifications.schemas import NotificationResponse, UnreadCountResponse
from app.modules.notifications.service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


def get_notification_service(
    session: DbSession,
    clock: Annotated[Clock, Depends(get_clock)],
) -> NotificationService:
    return NotificationService(session, clock)


NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]


@router.get("", response_model=Page[NotificationResponse])
async def list_notifications(
    user: AuthUser,
    page: PageParamsDep,
    service: NotificationServiceDep,
    unread_only: bool = False,
    group_id: uuid.UUID | None = None,
) -> Page[NotificationResponse]:
    """List current user's notifications."""
    return await service.list_my_notifications(
        user, page=page, unread_only=unread_only, group_id=group_id
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def get_unread_count(
    user: AuthUser,
    service: NotificationServiceDep,
) -> UnreadCountResponse:
    """Return unread notification count."""
    return await service.unread_count(user)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    user: AuthUser,
    service: NotificationServiceDep,
) -> NotificationResponse:
    """Mark one notification as read."""
    return await service.mark_read(notification_id, user)


@router.post("/read-all", response_model=UnreadCountResponse)
async def mark_all_notifications_read(
    user: AuthUser,
    service: NotificationServiceDep,
) -> UnreadCountResponse:
    """Mark all caller notifications as read."""
    return await service.mark_all_read(user)

"""API router for Announcements & Meetings module B13 (D03 B13)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.pagination import Page, PageParamsDep
from app.modules.communication.schemas import (
    AnnouncementCreateRequest,
    AnnouncementResponse,
    AnnouncementUpdateRequest,
    CommentCreateRequest,
    CommentResponse,
    MeetingAttendanceRequest,
    MeetingAttendanceResponse,
    MeetingCreateRequest,
    MeetingDecisionCreateRequest,
    MeetingDecisionResponse,
    MeetingMinutesRequest,
    MeetingResponse,
    MeetingRsvpRequest,
    MeetingUpdateRequest,
)
from app.modules.communication.service import CommunicationService

router = APIRouter(tags=["communication"])


def get_comm_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> CommunicationService:
    return CommunicationService(session, clock, AuditService(session, request))


CommServiceDep = Annotated[CommunicationService, Depends(get_comm_service)]


@router.get("/groups/{group_id}/announcements", response_model=Page[AnnouncementResponse])
async def list_announcements(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: CommServiceDep,
) -> Page[AnnouncementResponse]:
    """List group announcements (pinned first)."""
    return await service.list_announcements(group_id, user, page=page)


@router.post(
    "/groups/{group_id}/announcements",
    response_model=AnnouncementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_announcement(
    group_id: uuid.UUID,
    req: AnnouncementCreateRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> AnnouncementResponse:
    """Create a group announcement (Owner or Secretary)."""
    return await service.create_announcement(group_id, user, req)


@router.patch("/announcements/{announcement_id}", response_model=AnnouncementResponse)
async def update_announcement(
    announcement_id: uuid.UUID,
    req: AnnouncementUpdateRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> AnnouncementResponse:
    """Update an announcement."""
    return await service.update_announcement(announcement_id, user, req)


@router.delete("/announcements/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_announcement(
    announcement_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> Response:
    """Soft-delete an announcement."""
    await service.delete_announcement(announcement_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/announcements/{announcement_id}/comments", response_model=list[CommentResponse])
async def list_comments(
    announcement_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> list[CommentResponse]:
    """List comments on an announcement."""
    return await service.list_comments(announcement_id, user)


@router.post(
    "/announcements/{announcement_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_comment(
    announcement_id: uuid.UUID,
    req: CommentCreateRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> CommentResponse:
    """Post a comment on an announcement (active members)."""
    return await service.add_comment(announcement_id, user, req)


@router.post("/announcement-comments/{comment_id}/hide", response_model=CommentResponse)
async def hide_comment(
    comment_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> CommentResponse:
    """Hide a comment from regular members (Owner or Secretary)."""
    return await service.hide_comment(comment_id, user)


@router.get("/groups/{group_id}/meetings", response_model=list[MeetingResponse])
async def list_meetings(
    group_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> list[MeetingResponse]:
    """List group meetings."""
    return await service.list_meetings(group_id, user)


@router.post(
    "/groups/{group_id}/meetings",
    response_model=MeetingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_meeting(
    group_id: uuid.UUID,
    req: MeetingCreateRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingResponse:
    """Schedule a group meeting (Owner or Secretary)."""
    return await service.create_meeting(group_id, user, req)


@router.get("/meetings/{meeting_id}", response_model=MeetingResponse)
async def get_meeting(
    meeting_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingResponse:
    """Get meeting details."""
    return await service.get_meeting(meeting_id, user)


@router.patch("/meetings/{meeting_id}", response_model=MeetingResponse)
async def update_meeting(
    meeting_id: uuid.UUID,
    req: MeetingUpdateRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingResponse:
    """Update meeting metadata."""
    return await service.update_meeting(meeting_id, user, req)


@router.post("/meetings/{meeting_id}/cancel", response_model=MeetingResponse)
async def cancel_meeting(
    meeting_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingResponse:
    """Cancel a scheduled meeting."""
    return await service.cancel_meeting(meeting_id, user)


@router.put("/meetings/{meeting_id}/rsvp", response_model=MeetingAttendanceResponse)
async def rsvp_meeting(
    meeting_id: uuid.UUID,
    req: MeetingRsvpRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingAttendanceResponse:
    """Submit or update RSVP for a meeting (active members)."""
    return await service.rsvp_meeting(meeting_id, user, req)


@router.put("/meetings/{meeting_id}/attendance", response_model=list[MeetingAttendanceResponse])
async def record_attendance(
    meeting_id: uuid.UUID,
    req: MeetingAttendanceRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> list[MeetingAttendanceResponse]:
    """Record attendance after meeting scheduled start time (Owner or Secretary)."""
    return await service.record_attendance(meeting_id, user, req)


@router.put("/meetings/{meeting_id}/minutes", response_model=MeetingResponse)
async def save_minutes(
    meeting_id: uuid.UUID,
    req: MeetingMinutesRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingResponse:
    """Save meeting minutes with optimistic concurrency check."""
    return await service.save_minutes(meeting_id, user, req)


@router.get("/meetings/{meeting_id}/decisions", response_model=list[MeetingDecisionResponse])
async def list_decisions(
    meeting_id: uuid.UUID,
    user: AuthUser,
    service: CommServiceDep,
) -> list[MeetingDecisionResponse]:
    """List decisions recorded at a meeting."""
    return await service.list_decisions(meeting_id, user)


@router.post(
    "/meetings/{meeting_id}/decisions",
    response_model=MeetingDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_decision(
    meeting_id: uuid.UUID,
    req: MeetingDecisionCreateRequest,
    user: AuthUser,
    service: CommServiceDep,
) -> MeetingDecisionResponse:
    """Record a decision made at a meeting."""
    return await service.add_decision(meeting_id, user, req)

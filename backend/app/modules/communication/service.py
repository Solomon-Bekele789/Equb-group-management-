"""Service layer for Announcements & Meetings B13 (D03 B13)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import cast

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import (
    CurrentUser,
    require_active_member,
    require_member,
    require_role,
    require_writable_group,
)
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.communication import (
    Announcement,
    AnnouncementComment,
    Meeting,
    MeetingAttendance,
    MeetingDecision,
)
from app.models.membership import Membership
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
    MeetingStatus,
    MeetingUpdateRequest,
)

_COMM_EDIT_ROLES = {"owner", "secretary"}


def _to_ann(a: Announcement) -> AnnouncementResponse:
    return AnnouncementResponse(
        id=a.id,
        group_id=a.group_id,
        author_id=a.author_id,
        title=a.title,
        body=a.body,
        pinned=a.pinned,
        notify=a.notify,
        published_at=a.published_at,
        created_at=a.created_at,
    )


def _to_meeting(m: Meeting) -> MeetingResponse:
    return MeetingResponse(
        id=m.id,
        group_id=m.group_id,
        title=m.title,
        agenda=m.agenda,
        scheduled_at=m.scheduled_at,
        duration_min=m.duration_min,
        location=m.location,
        online_url=m.online_url,
        status=cast(MeetingStatus, m.status),
        minutes=m.minutes,
        minutes_updated_by=m.minutes_updated_by,
        created_by=m.created_by,
        version=m.version,
        created_at=m.created_at,
    )


class CommunicationService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.audit = audit

    async def list_announcements(
        self, group_id: uuid.UUID, user: CurrentUser, *, page: PageParams
    ) -> Page[AnnouncementResponse]:
        await require_member(group_id, user, self.session)
        stmt = select(Announcement).where(
            Announcement.group_id == group_id,
            Announcement.deleted_at.is_(None),
        )
        if page.cursor:
            c_pub_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_pub = datetime.fromisoformat(str(c_pub_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Announcement.published_at < c_pub,
                    and_(Announcement.published_at == c_pub, Announcement.id < c_id),
                )
            )
        stmt = stmt.order_by(
            Announcement.pinned.desc(),
            Announcement.published_at.desc(),
            Announcement.id.desc(),
        ).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        return build_page(
            [_to_ann(r) for r in rows],
            page.limit,
            lambda r: (r.published_at.isoformat(), str(r.id)),
        )

    async def create_announcement(
        self, group_id: uuid.UUID, user: CurrentUser, req: AnnouncementCreateRequest
    ) -> AnnouncementResponse:
        ctx = await require_role(group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True)
        await require_writable_group(group_id, self.session)
        now = self.clock.now()
        ann = Announcement(
            id=uuid.uuid4(),
            group_id=group_id,
            author_id=user.user_id,
            title=req.title,
            body=req.body,
            pinned=req.pinned,
            notify=req.notify,
            published_at=now,
            created_at=now,
        )
        self.session.add(ann)
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="announcement.created",
                entity_type="announcement",
                entity_id=ann.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"title": ann.title, "pinned": ann.pinned},
            )
        return _to_ann(ann)

    async def update_announcement(
        self,
        announcement_id: uuid.UUID,
        user: CurrentUser,
        req: AnnouncementUpdateRequest,
    ) -> AnnouncementResponse:
        ann = (
            await self.session.execute(
                select(Announcement).where(
                    Announcement.id == announcement_id,
                    Announcement.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if ann is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            ann.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True
        )
        if req.title is not None:
            ann.title = req.title
        if req.body is not None:
            ann.body = req.body
        if req.pinned is not None:
            ann.pinned = req.pinned
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="announcement.updated",
                entity_type="announcement",
                entity_id=ann.id,
                group_id=ann.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
            )
        return _to_ann(ann)

    async def delete_announcement(self, announcement_id: uuid.UUID, user: CurrentUser) -> None:
        ann = (
            await self.session.execute(
                select(Announcement).where(
                    Announcement.id == announcement_id,
                    Announcement.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if ann is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            ann.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True
        )
        ann.deleted_at = self.clock.now()
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="announcement.deleted",
                entity_type="announcement",
                entity_id=ann.id,
                group_id=ann.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
            )

    async def list_comments(
        self, announcement_id: uuid.UUID, user: CurrentUser
    ) -> list[CommentResponse]:
        ann = (
            await self.session.execute(
                select(Announcement).where(
                    Announcement.id == announcement_id,
                    Announcement.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if ann is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(ann.group_id, user, self.session)
        stmt = select(AnnouncementComment).where(
            AnnouncementComment.announcement_id == announcement_id
        )
        if ctx.role not in _COMM_EDIT_ROLES:
            stmt = stmt.where(AnnouncementComment.hidden_at.is_(None))
        stmt = stmt.order_by(AnnouncementComment.created_at.asc())
        rows = list((await self.session.execute(stmt)).scalars().all())
        return [
            CommentResponse(
                id=c.id,
                announcement_id=c.announcement_id,
                author_id=c.author_id,
                body=c.body,
                hidden_by=c.hidden_by,
                hidden_at=c.hidden_at,
                created_at=c.created_at,
            )
            for c in rows
        ]

    async def add_comment(
        self, announcement_id: uuid.UUID, user: CurrentUser, req: CommentCreateRequest
    ) -> CommentResponse:
        ann = (
            await self.session.execute(
                select(Announcement).where(
                    Announcement.id == announcement_id,
                    Announcement.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if ann is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_active_member(ann.group_id, user, self.session)
        await require_writable_group(ann.group_id, self.session)
        comment = AnnouncementComment(
            id=uuid.uuid4(),
            announcement_id=ann.id,
            author_id=user.user_id,
            body=req.body,
            created_at=self.clock.now(),
        )
        self.session.add(comment)
        await self.session.flush()
        return CommentResponse(
            id=comment.id,
            announcement_id=comment.announcement_id,
            author_id=comment.author_id,
            body=comment.body,
            hidden_by=None,
            hidden_at=None,
            created_at=comment.created_at,
        )

    async def hide_comment(self, comment_id: uuid.UUID, user: CurrentUser) -> CommentResponse:
        comment = (
            await self.session.execute(
                select(AnnouncementComment).where(AnnouncementComment.id == comment_id)
            )
        ).scalar_one_or_none()
        if comment is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ann = (
            await self.session.execute(
                select(Announcement).where(Announcement.id == comment.announcement_id)
            )
        ).scalar_one()
        ctx = await require_role(
            ann.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True
        )
        comment.hidden_by = user.user_id
        comment.hidden_at = self.clock.now()
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="announcement_comment.hidden",
                entity_type="announcement_comment",
                entity_id=comment.id,
                group_id=ann.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
            )
        return CommentResponse(
            id=comment.id,
            announcement_id=comment.announcement_id,
            author_id=comment.author_id,
            body=comment.body,
            hidden_by=comment.hidden_by,
            hidden_at=comment.hidden_at,
            created_at=comment.created_at,
        )

    # --- Meetings ---

    async def list_meetings(self, group_id: uuid.UUID, user: CurrentUser) -> list[MeetingResponse]:
        await require_member(group_id, user, self.session)
        rows = list(
            (
                await self.session.execute(
                    select(Meeting)
                    .where(Meeting.group_id == group_id)
                    .order_by(Meeting.scheduled_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_meeting(r) for r in rows]

    async def create_meeting(
        self, group_id: uuid.UUID, user: CurrentUser, req: MeetingCreateRequest
    ) -> MeetingResponse:
        ctx = await require_role(group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True)
        await require_writable_group(group_id, self.session)
        now = self.clock.now()
        if req.scheduled_at <= now:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Meeting scheduled_at must be in the future.",
            )
        meeting = Meeting(
            id=uuid.uuid4(),
            group_id=group_id,
            title=req.title,
            agenda=req.agenda,
            scheduled_at=req.scheduled_at,
            duration_min=req.duration_min,
            location=req.location,
            online_url=req.online_url,
            status="scheduled",
            created_by=user.user_id,
            version=1,
            created_at=now,
        )
        self.session.add(meeting)
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="meeting.created",
                entity_type="meeting",
                entity_id=meeting.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"title": meeting.title, "scheduled_at": meeting.scheduled_at.isoformat()},
            )
        return _to_meeting(meeting)

    async def get_meeting(self, meeting_id: uuid.UUID, user: CurrentUser) -> MeetingResponse:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_member(meeting.group_id, user, self.session)
        return _to_meeting(meeting)

    async def update_meeting(
        self, meeting_id: uuid.UUID, user: CurrentUser, req: MeetingUpdateRequest
    ) -> MeetingResponse:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(meeting.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True)
        if meeting.status == "cancelled":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        if req.title is not None:
            meeting.title = req.title
        if req.agenda is not None:
            meeting.agenda = req.agenda
        if req.scheduled_at is not None:
            meeting.scheduled_at = req.scheduled_at
        if req.duration_min is not None:
            meeting.duration_min = req.duration_min
        if req.location is not None:
            meeting.location = req.location
        if req.online_url is not None:
            meeting.online_url = req.online_url
        meeting.version += 1
        await self.session.flush()
        return _to_meeting(meeting)

    async def cancel_meeting(self, meeting_id: uuid.UUID, user: CurrentUser) -> MeetingResponse:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            meeting.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True
        )
        if meeting.status != "scheduled":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        meeting.status = "cancelled"
        meeting.version += 1
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="meeting.cancelled",
                entity_type="meeting",
                entity_id=meeting.id,
                group_id=meeting.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
            )
        return _to_meeting(meeting)

    async def rsvp_meeting(
        self, meeting_id: uuid.UUID, user: CurrentUser, req: MeetingRsvpRequest
    ) -> MeetingAttendanceResponse:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if meeting.status != "scheduled":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        ctx = await require_active_member(meeting.group_id, user, self.session)

        row = (
            await self.session.execute(
                select(MeetingAttendance).where(
                    MeetingAttendance.meeting_id == meeting_id,
                    MeetingAttendance.membership_id == ctx.membership_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            row = MeetingAttendance(
                meeting_id=meeting_id,
                membership_id=ctx.membership_id,
                rsvp=req.rsvp,
            )
            self.session.add(row)
        else:
            row.rsvp = req.rsvp
        await self.session.flush()
        return MeetingAttendanceResponse(
            meeting_id=row.meeting_id,
            membership_id=row.membership_id,
            rsvp=row.rsvp,
            status=row.status,
            recorded_by=row.recorded_by,
        )

    async def record_attendance(
        self, meeting_id: uuid.UUID, user: CurrentUser, req: MeetingAttendanceRequest
    ) -> list[MeetingAttendanceResponse]:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(meeting.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True)
        if meeting.status == "cancelled":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        if self.clock.now() < meeting.scheduled_at:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Attendance can only be recorded at or after meeting start time.",
            )

        valid_mids = set(
            (
                await self.session.execute(
                    select(Membership.id).where(Membership.group_id == meeting.group_id)
                )
            )
            .scalars()
            .all()
        )
        out: list[MeetingAttendanceResponse] = []
        for entry in req.entries:
            if entry.membership_id not in valid_mids:
                raise AppError(ErrorCode.NOT_FOUND, message="Membership not in this group.")
            row = (
                await self.session.execute(
                    select(MeetingAttendance).where(
                        MeetingAttendance.meeting_id == meeting_id,
                        MeetingAttendance.membership_id == entry.membership_id,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                row = MeetingAttendance(
                    meeting_id=meeting_id,
                    membership_id=entry.membership_id,
                    status=entry.status,
                    recorded_by=user.user_id,
                )
                self.session.add(row)
            else:
                row.status = entry.status
                row.recorded_by = user.user_id
            out.append(
                MeetingAttendanceResponse(
                    meeting_id=row.meeting_id,
                    membership_id=row.membership_id,
                    rsvp=row.rsvp,
                    status=row.status,
                    recorded_by=row.recorded_by,
                )
            )
        await self.session.flush()
        return out

    async def save_minutes(
        self, meeting_id: uuid.UUID, user: CurrentUser, req: MeetingMinutesRequest
    ) -> MeetingResponse:
        meeting = (
            await self.session.execute(
                select(Meeting).where(Meeting.id == meeting_id).with_for_update()
            )
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            meeting.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True
        )
        if meeting.status == "cancelled":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        if meeting.version != req.version:
            raise AppError(
                ErrorCode.CONFLICT,
                message="Meeting minutes were modified concurrently. Reload and retry.",
            )
        meeting.minutes = req.minutes
        meeting.minutes_updated_by = user.user_id
        if meeting.status == "scheduled":
            meeting.status = "held"
        meeting.version += 1
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="meeting.minutes_updated",
                entity_type="meeting",
                entity_id=meeting.id,
                group_id=meeting.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"version": meeting.version, "status": meeting.status},
            )
        return _to_meeting(meeting)

    async def list_decisions(
        self, meeting_id: uuid.UUID, user: CurrentUser
    ) -> list[MeetingDecisionResponse]:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_member(meeting.group_id, user, self.session)
        rows = list(
            (
                await self.session.execute(
                    select(MeetingDecision)
                    .where(MeetingDecision.meeting_id == meeting_id)
                    .order_by(MeetingDecision.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [
            MeetingDecisionResponse(
                id=d.id,
                meeting_id=d.meeting_id,
                text=d.text,
                poll_id=d.poll_id,
                created_by=d.created_by,
                created_at=d.created_at,
            )
            for d in rows
        ]

    async def add_decision(
        self, meeting_id: uuid.UUID, user: CurrentUser, req: MeetingDecisionCreateRequest
    ) -> MeetingDecisionResponse:
        meeting = (
            await self.session.execute(select(Meeting).where(Meeting.id == meeting_id))
        ).scalar_one_or_none()
        if meeting is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(meeting.group_id, _COMM_EDIT_ROLES, user, self.session, active_only=True)
        decision = MeetingDecision(
            id=uuid.uuid4(),
            meeting_id=meeting_id,
            text=req.text,
            poll_id=req.poll_id,
            created_by=user.user_id,
            created_at=self.clock.now(),
        )
        self.session.add(decision)
        await self.session.flush()
        return MeetingDecisionResponse(
            id=decision.id,
            meeting_id=decision.meeting_id,
            text=decision.text,
            poll_id=decision.poll_id,
            created_by=decision.created_by,
            created_at=decision.created_at,
        )

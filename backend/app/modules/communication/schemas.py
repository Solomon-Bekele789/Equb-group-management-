"""Pydantic schemas for Announcements & Meetings B13 (D03 B13)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schemas import ApiModel

MeetingStatus = Literal["scheduled", "held", "cancelled"]
RsvpStatus = Literal["going", "maybe", "declined"]
AttendanceStatus = Literal["present", "absent", "excused"]


class AnnouncementCreateRequest(ApiModel):
    title: str = Field(min_length=3, max_length=120)
    body: str = Field(min_length=1, max_length=5000)
    pinned: bool = False
    notify: bool = True


class AnnouncementUpdateRequest(ApiModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    body: str | None = Field(default=None, min_length=1, max_length=5000)
    pinned: bool | None = None


class AnnouncementResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    author_id: uuid.UUID
    title: str
    body: str
    pinned: bool
    notify: bool
    published_at: datetime
    created_at: datetime


class CommentCreateRequest(ApiModel):
    body: str = Field(min_length=1, max_length=2000)


class CommentResponse(ApiModel):
    id: uuid.UUID
    announcement_id: uuid.UUID
    author_id: uuid.UUID
    body: str
    hidden_by: uuid.UUID | None = None
    hidden_at: datetime | None = None
    created_at: datetime


class MeetingCreateRequest(ApiModel):
    title: str = Field(min_length=3, max_length=120)
    agenda: str | None = Field(default=None, max_length=5000)
    scheduled_at: datetime
    duration_min: int | None = Field(default=None, ge=5, le=480)
    location: str | None = Field(default=None, max_length=300)
    online_url: str | None = Field(default=None, max_length=500)


class MeetingUpdateRequest(ApiModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    agenda: str | None = Field(default=None, max_length=5000)
    scheduled_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=5, le=480)
    location: str | None = Field(default=None, max_length=300)
    online_url: str | None = Field(default=None, max_length=500)


class MeetingRsvpRequest(ApiModel):
    rsvp: RsvpStatus


class AttendanceEntryInput(ApiModel):
    membership_id: uuid.UUID
    status: AttendanceStatus


class MeetingAttendanceRequest(ApiModel):
    entries: list[AttendanceEntryInput] = Field(min_length=1, max_length=500)


class MeetingMinutesRequest(ApiModel):
    minutes: str = Field(min_length=1, max_length=20000)
    version: int = Field(ge=1)


class MeetingDecisionCreateRequest(ApiModel):
    text: str = Field(min_length=3, max_length=1000)
    poll_id: uuid.UUID | None = None


class MeetingDecisionResponse(ApiModel):
    id: uuid.UUID
    meeting_id: uuid.UUID
    text: str
    poll_id: uuid.UUID | None = None
    created_by: uuid.UUID
    created_at: datetime


class MeetingAttendanceResponse(ApiModel):
    meeting_id: uuid.UUID
    membership_id: uuid.UUID
    rsvp: str | None = None
    status: str | None = None
    recorded_by: uuid.UUID | None = None


class MeetingResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    title: str
    agenda: str | None = None
    scheduled_at: datetime
    duration_min: int | None = None
    location: str | None = None
    online_url: str | None = None
    status: MeetingStatus
    minutes: str | None = None
    minutes_updated_by: uuid.UUID | None = None
    created_by: uuid.UUID
    version: int
    created_at: datetime

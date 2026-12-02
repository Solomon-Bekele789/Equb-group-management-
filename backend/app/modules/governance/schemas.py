"""Pydantic schemas for Polls, Votes & Rule Changes B14 (D03 B14)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.core.schemas import ApiModel

PollKind = Literal["poll", "proposal"]
PollStatus = Literal["open", "passed", "rejected", "cancelled"]
VoteChoice = Literal["yes", "no", "abstain"]
RuleChangeStatus = Literal["pending_application", "applied", "cancelled"]


class PollCreateRequest(ApiModel):
    kind: PollKind
    title: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    closes_at: datetime
    options: list[str] = Field(default_factory=list, max_length=10)
    proposed_changes: dict[str, Any] | None = None


class PollOptionResponse(ApiModel):
    id: uuid.UUID
    label: str
    sort: int
    votes_count: int = 0


class PollResultResponse(ApiModel):
    poll_id: uuid.UUID
    status: PollStatus
    eligible_count: int
    total_cast: int
    quorum_percent: int
    threshold_percent: int
    quorum_met: bool
    result_reason: str | None = None
    breakdown: dict[str, int] = Field(default_factory=dict)


class PollResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    kind: PollKind
    title: str
    description: str | None = None
    status: PollStatus
    opens_at: datetime
    closes_at: datetime
    quorum_percent: int
    threshold_percent: int
    eligible_count: int
    rule_change_id: uuid.UUID | None = None
    proposed_changes: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    result_reason: str | None = None
    created_by: uuid.UUID
    closed_at: datetime | None = None
    created_at: datetime
    options: list[PollOptionResponse] = Field(default_factory=list)
    my_vote: dict[str, Any] | None = None


class VoteCastRequest(ApiModel):
    choice: VoteChoice | None = None
    option_id: uuid.UUID | None = None


class VoteResponse(ApiModel):
    poll_id: uuid.UUID
    membership_id: uuid.UUID
    choice: VoteChoice | None = None
    option_id: uuid.UUID | None = None
    cast_at: datetime
    changed_at: datetime | None = None


class RuleChangeCreateRequest(ApiModel):
    changes: dict[str, Any]


class RuleChangeResponse(ApiModel):
    id: uuid.UUID
    group_id: uuid.UUID
    poll_id: uuid.UUID | None = None
    proposed_by: uuid.UUID
    changes: dict[str, Any]
    status: RuleChangeStatus
    effective_from_round_no: int | None = None
    applied_by: uuid.UUID | None = None
    applied_at: datetime | None = None
    created_at: datetime

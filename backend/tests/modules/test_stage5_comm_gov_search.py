"""Stage 5 tests for B13 (Communication), B14 (Polls/Votes/Rules), and B17 (Search)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.clock import FixedClock, get_clock
from app.core.database import get_session
from app.core.errors import AppError, ErrorCode
from app.main import create_app
from app.models.approval import ApprovalRequest
from app.models.communication import Announcement, AnnouncementComment, Meeting
from app.models.group import Group, GroupSettings
from app.models.membership import Membership
from app.models.poll import Poll, RuleChange, Vote
from app.modules.approvals.executors import _RuleChangeApplyHandler
from app.modules.approvals.service import ApprovalService
from app.modules.communication.schemas import (
    AnnouncementCreateRequest,
    AttendanceEntryInput,
    CommentCreateRequest,
    MeetingAttendanceRequest,
    MeetingCreateRequest,
    MeetingMinutesRequest,
)
from app.modules.communication.service import CommunicationService
from app.modules.governance.schemas import (
    RuleChangeCreateRequest,
    VoteCastRequest,
)
from app.modules.governance.service import (
    GovernanceService,
    close_due_polls,
    validate_rule_change_payload,
)


def _res(
    scalar: object = None, *, all_rows: list[object] | None = None, first: object = None
) -> MagicMock:
    m = MagicMock()
    m.scalar_one_or_none.return_value = scalar
    m.scalar_one.return_value = scalar
    m.scalar.return_value = scalar
    m.first.return_value = first
    m.one.return_value = scalar
    m.scalars.return_value.all.return_value = all_rows or []
    m.all.return_value = all_rows or []
    return m


def _client(session: AsyncMock, user: CurrentUser, clock: FixedClock) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_clock] = lambda: clock
    return TestClient(app)


@pytest.mark.asyncio
async def test_b13_announcements_comments_scoping_and_meetings() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    member_uid = uuid.uuid4()
    suspended_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    owner_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="Member",
        role="member",
        status="active",
    )
    suspended_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=suspended_uid,
        member_no=3,
        display_name="Suspended",
        role="member",
        status="suspended",
    )

    session = AsyncMock()
    session.add = MagicMock()
    svc = CommunicationService(session, clock)

    # 1. Create announcement on active group
    session.execute.side_effect = [_res(owner_m), _res("active")]
    ann_res = await svc.create_announcement(
        group_id,
        CurrentUser(user_id=owner_uid),
        AnnouncementCreateRequest(title="Monthly notice", body="Bring cash.", pinned=True),
    )
    assert ann_res.pinned is True

    # 2. Suspended member blocked from commenting
    ann_orm = Announcement(
        id=ann_res.id,
        group_id=group_id,
        author_id=owner_uid,
        title="Monthly notice",
        body="Bring cash.",
        pinned=True,
        notify=True,
        published_at=now,
        created_at=now,
    )
    session.execute.side_effect = [_res(ann_orm), _res(suspended_m)]
    with pytest.raises(AppError) as err_susp:
        await svc.add_comment(
            ann_orm.id,
            CurrentUser(user_id=suspended_uid),
            CommentCreateRequest(body="Wait"),
        )
    assert err_susp.value.code == ErrorCode.MEMBERSHIP_NOT_ACTIVE

    # 3. Hidden comment filtered by query predicate for regular member
    vis_comment = AnnouncementComment(
        id=uuid.uuid4(),
        announcement_id=ann_orm.id,
        author_id=member_uid,
        body="Visible comment",
        created_at=now,
    )
    session.execute.side_effect = [_res(ann_orm), _res(member_m), _res(all_rows=[vis_comment])]
    comments = await svc.list_comments(ann_orm.id, CurrentUser(user_id=member_uid))
    assert len(comments) == 1

    # 4. Past meeting creation rejected
    session.execute.side_effect = [_res(owner_m), _res("active")]
    with pytest.raises(AppError) as err_past:
        await svc.create_meeting(
            group_id,
            CurrentUser(user_id=owner_uid),
            MeetingCreateRequest(title="Past meeting", scheduled_at=now - timedelta(hours=1)),
        )
    assert err_past.value.code == ErrorCode.VALIDATION_ERROR

    # 5. Attendance rejected before scheduled_at
    future_meeting = Meeting(
        id=uuid.uuid4(),
        group_id=group_id,
        title="Cycle Sync",
        scheduled_at=now + timedelta(hours=4),
        status="scheduled",
        created_by=owner_uid,
        version=1,
        created_at=now,
    )
    session.execute.side_effect = [_res(future_meeting), _res(owner_m)]
    with pytest.raises(AppError) as err_early_att:
        await svc.record_attendance(
            future_meeting.id,
            CurrentUser(user_id=owner_uid),
            MeetingAttendanceRequest(
                entries=[AttendanceEntryInput(membership_id=member_m.id, status="present")]
            ),
        )
    assert err_early_att.value.code == ErrorCode.RULE_VIOLATION

    # 6. Minutes version conflict & status='held' transition
    session.execute.side_effect = [_res(future_meeting), _res(owner_m)]
    with pytest.raises(AppError) as err_conf:
        await svc.save_minutes(
            future_meeting.id,
            CurrentUser(user_id=owner_uid),
            MeetingMinutesRequest(minutes="Notes", version=99),
        )
    assert err_conf.value.code == ErrorCode.CONFLICT

    session.execute.side_effect = [_res(future_meeting), _res(owner_m)]
    saved = await svc.save_minutes(
        future_meeting.id,
        CurrentUser(user_id=owner_uid),
        MeetingMinutesRequest(minutes="Approved schedule", version=1),
    )
    assert saved.status == "held"
    assert saved.version == 2


@pytest.mark.asyncio
async def test_b14_polls_threshold_early_close_and_rule_change_apply() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    m2_uid = uuid.uuid4()
    m3_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-514",
        name="Gov Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        interval_days=None,
        schedule_calendar="gregorian",
        rounds_total=4,
        start_date=date(2026, 12, 1),
        due_offset_days=0,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=owner_uid,
        version=1,
    )
    settings = GroupSettings(
        group_id=group_id,
        penalty_enabled=False,
        penalty_recurring=False,
        allow_partial_payments=True,
        payout_requires_full_collection=True,
        payout_deduction_type="none",
        payout_deduction_value=Decimal("0.00"),
        require_reconciliation_on_close=True,
        reminder_days=[3, 1, 0],
        voting_required_for_rule_changes=True,
        quorum_percent=50,
        approval_threshold_percent=50,
        allow_member_join_requests=True,
        sms_enabled=False,
        version=1,
        updated_by=owner_uid,
    )
    m1 = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    m2 = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=m2_uid,
        member_no=2,
        display_name="M2",
        role="member",
        status="active",
    )

    session = AsyncMock()
    session.add = MagicMock()
    approvals = ApprovalService(session, clock)
    gov = GovernanceService(session, clock, approvals)

    # 1. Immutable rule fields rejected
    with pytest.raises(AppError) as err_imm:
        validate_rule_change_payload({"rounds_total": 10})
    assert err_imm.value.code == ErrorCode.RULE_VIOLATION

    # 2. Direct rule change blocked when voting_required_for_rule_changes=True
    session.execute.side_effect = [_res(m1), _res("active"), _res(settings)]
    with pytest.raises(AppError) as err_vote_req:
        await gov.create_direct_rule_change(
            group_id,
            CurrentUser(user_id=owner_uid),
            RuleChangeCreateRequest(changes={"grace_days": 5}),
        )
    assert err_vote_req.value.code == ErrorCode.APPROVAL_REQUIRED

    # 3. Exact 50% YES tie fails strictly greater than 50% threshold!
    tie_poll = Poll(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="proposal",
        title="Raise contribution?",
        status="open",
        opens_at=now - timedelta(days=2),
        closes_at=now - timedelta(minutes=5),
        quorum_percent=50,
        threshold_percent=50,
        eligible_count=2,
        proposed_changes={"contribution_amount": "1500.00"},
        created_by=owner_uid,
        created_at=now - timedelta(days=2),
    )
    v_yes = Vote(poll_id=tie_poll.id, membership_id=m1.id, choice="yes", cast_at=now)
    v_no = Vote(poll_id=tie_poll.id, membership_id=m2.id, choice="no", cast_at=now)
    session.execute.side_effect = [
        _res(all_rows=[tie_poll]),  # due_polls
        _res(all_rows=[v_yes, v_no]),  # votes
    ]
    closed_cnt = await close_due_polls(session, clock)
    assert closed_cnt == 1
    assert tie_poll.status == "rejected"
    assert tie_poll.result_reason == "threshold_not_met"

    # 4. Quorum not met also rejects
    quorum_poll = Poll(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="proposal",
        title="Low turnout",
        status="open",
        opens_at=now - timedelta(days=2),
        closes_at=now - timedelta(minutes=1),
        quorum_percent=75,
        threshold_percent=50,
        eligible_count=4,
        proposed_changes={"grace_days": 4},
        created_by=owner_uid,
        created_at=now - timedelta(days=2),
    )
    session.execute.side_effect = [
        _res(all_rows=[quorum_poll]),
        _res(
            all_rows=[Vote(poll_id=quorum_poll.id, membership_id=m1.id, choice="yes", cast_at=now)]
        ),
    ]
    await close_due_polls(session, clock)
    assert quorum_poll.status == "rejected"
    assert quorum_poll.result_reason == "quorum_not_met"

    # 5. Vote change + early close when all 2 eligible active members vote yes
    passing_poll = Poll(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="proposal",
        title="Grace 4 days",
        status="open",
        opens_at=now - timedelta(hours=1),
        closes_at=now + timedelta(days=5),
        quorum_percent=50,
        threshold_percent=50,
        eligible_count=2,
        proposed_changes={"grace_days": 4, "contribution_amount": "1500.00"},
        created_by=owner_uid,
        created_at=now - timedelta(hours=1),
    )
    existing_vote = Vote(poll_id=passing_poll.id, membership_id=m1.id, choice="no", cast_at=now)
    session.execute.side_effect = [
        _res(passing_poll),
        _res(m1),
        _res(existing_vote),  # change vote no -> yes
        _res(1),  # cast_count = 1 (< 2, stays open)
    ]
    changed_vote = await gov.cast_vote(
        passing_poll.id, CurrentUser(user_id=owner_uid), VoteCastRequest(choice="yes")
    )
    assert changed_vote.choice == "yes"
    assert passing_poll.status == "open"

    v2 = Vote(poll_id=passing_poll.id, membership_id=m2.id, choice="yes", cast_at=now)
    session.execute.side_effect = [
        _res(passing_poll),
        _res(m2),
        _res(None),  # m2's first vote
        _res(2),  # cast_count == eligible_count (2) -> triggers early _finalize_poll!
        _res(all_rows=[existing_vote, v2]),
    ]
    await gov.cast_vote(passing_poll.id, CurrentUser(user_id=m2_uid), VoteCastRequest(choice="yes"))
    assert passing_poll.status == "passed"
    assert passing_poll.rule_change_id is not None

    # 6. Apply RuleChange via _RuleChangeApplyHandler: updates scheduled round pointer & writes history
    rc = RuleChange(
        id=passing_poll.rule_change_id,
        group_id=group_id,
        poll_id=passing_poll.id,
        proposed_by=owner_uid,
        changes={"grace_days": 4, "contribution_amount": "1500.00"},
        status="pending_application",
        created_at=now,
    )
    app_req = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="rule_change_apply",
        subject_type="rule_change",
        subject_id=rc.id,
        payload={"rule_change_id": str(rc.id)},
        payload_hash="h",
        requested_by=owner_uid,
        status="approved",
        required_count=1,
        expires_at=now + timedelta(days=7),
        created_at=now,
    )
    handler = _RuleChangeApplyHandler()
    session.execute.side_effect = [
        _res(rc),  # validate
        _res(rc),  # execute_apply_rule_change Lock RuleChange
        _res(group),  # Lock Group
        _res(settings),  # Lock Settings
        _res(3),  # MIN(round_no) where status='scheduled' (rounds 1 open, 2 closed, 3 scheduled!)
        _res(0),  # MAX(GroupSettingsHistory.version)
    ]
    await handler.validate(session, app_req)
    exec_out = await handler.execute(session, app_req, m3_uid, clock, None)
    assert exec_out["effective_from_round_no"] == 3
    assert group.grace_days == 4
    assert group.contribution_amount == Decimal("1500.00")
    assert rc.status == "applied"


def test_b17_search_role_scoping_and_validation() -> None:
    group_id = uuid.uuid4()
    member_uid = uuid.uuid4()
    clock = FixedClock(datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()

    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="አበበ ከበደ",
        role="member",
        status="active",
    )
    ann = Announcement(
        id=uuid.uuid4(),
        group_id=group_id,
        author_id=uuid.uuid4(),
        title="አበበ Notice",
        body="Text",
        pinned=False,
        notify=True,
        published_at=clock.now(),
        created_at=clock.now(),
    )

    client = _client(session, CurrentUser(user_id=member_uid, display_name="Abebe"), clock)

    # 1. Short query (< 2 chars) fails validation
    r_short = client.get(f"/api/v1/groups/{group_id}/search?q=a")
    assert r_short.status_code == 422

    # 2. Invalid types rejected
    session.execute.side_effect = [_res(member_m)]
    r_bad_type = client.get(f"/api/v1/groups/{group_id}/search?q=ab&types=unknown_type")
    assert r_bad_type.status_code == 422

    # 3. Member Amharic search scopes cleanly without ledger/documents queries for regular members
    session.execute.side_effect = [
        _res(member_m),
        _res(all_rows=[member_m]),  # members
        _res(all_rows=[ann]),  # announcements
    ]
    r_ok = client.get(
        f"/api/v1/groups/{group_id}/search",
        params={"q": "አበበ", "types": "members,announcements"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["results"]["members"][0]["title"] == "አበበ ከበደ"
    assert body["results"]["announcements"][0]["title"] == "አበበ Notice"

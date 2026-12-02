"""Router & service regression tests for Stage 1 fixes across B03-B06, B18, B19."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.clock import FixedClock, get_clock
from app.core.database import get_session
from app.core.errors import ErrorCode
from app.main import create_app
from app.models.audit import AuditLog
from app.models.draw import Draw
from app.models.group import Group, GroupSettings
from app.models.membership import Membership
from app.models.round import Obligation, Round
from app.modules.groups.service import GroupService
from app.modules.memberships.service import MembershipService


def _make_user(uid: uuid.UUID | None = None, *, admin: bool = False) -> CurrentUser:
    return CurrentUser(
        user_id=uid or uuid.uuid4(),
        email="user@example.com",
        display_name="Test User",
        is_platform_admin=admin,
    )


def _client_for(
    user: CurrentUser,
    session_obj: object,
    *,
    clock: FixedClock | None = None,
) -> TestClient:
    app = create_app()

    async def _fake_session() -> AsyncIterator[object]:
        yield session_obj

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_session] = _fake_session
    if clock is not None:
        app.dependency_overrides[get_clock] = lambda: clock
    return TestClient(app)


def test_b05_get_payout_order_router_works_and_hides_member_phones() -> None:
    group_id = uuid.uuid4()
    member_user = _make_user()
    caller_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_user.user_id,
        member_no=1,
        display_name="Member One",
        phone="+251911000001",
        role="member",
        status="active",
        payout_position=1,
    )
    other_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uuid.uuid4(),
        member_no=2,
        display_name="Member Two",
        phone="+251911000002",
        role="member",
        status="active",
        payout_position=2,
    )
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Test Equb",
        status="draft",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="weekly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 5),
        payout_method="fixed_rotation",
        created_by=uuid.uuid4(),
    )

    session = AsyncMock()
    session.in_transaction = MagicMock(return_value=False)

    r_caller = MagicMock()
    r_caller.scalar_one_or_none.return_value = caller_m
    r_group = MagicMock()
    r_group.scalar_one_or_none.return_value = group
    r_members = MagicMock()
    r_members.scalars.return_value.all.return_value = [caller_m, other_m]

    session.execute.side_effect = [r_caller, r_group, r_members]

    with _client_for(member_user, session) as client:
        resp = client.get(f"/api/v1/groups/{group_id}/payout-order")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_complete"] is True
    assert data["order"][0]["phone"] == "+251911000001"  # own phone visible
    assert data["order"][1]["phone"] is None  # other member's phone hidden


def test_b04_revoke_invitation_requires_officer_role() -> None:
    group_id = uuid.uuid4()
    inv_id = uuid.uuid4()
    regular_user = _make_user()
    regular_member = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=regular_user.user_id,
        member_no=2,
        display_name="Regular",
        role="member",
        status="active",
    )

    session = AsyncMock()
    session.in_transaction = MagicMock(return_value=False)
    r_inv_gid = MagicMock()
    r_inv_gid.scalar_one_or_none.return_value = group_id
    r_member = MagicMock()
    r_member.scalar_one_or_none.return_value = regular_member
    session.execute.side_effect = [r_inv_gid, r_member]

    with _client_for(regular_user, session) as client:
        resp = client.delete(f"/api/v1/invitations/{inv_id}")
    assert resp.status_code == 403
    assert resp.json()["code"] == ErrorCode.AUTH_FORBIDDEN


def test_b04_reject_join_request_blocks_non_members_with_404() -> None:
    group_id = uuid.uuid4()
    req_id = uuid.uuid4()
    outsider = _make_user()

    session = AsyncMock()
    session.in_transaction = MagicMock(return_value=False)
    r_req_gid = MagicMock()
    r_req_gid.scalar_one_or_none.return_value = group_id
    r_no_member = MagicMock()
    r_no_member.scalar_one_or_none.return_value = None
    session.execute.side_effect = [r_req_gid, r_no_member]

    with _client_for(outsider, session) as client:
        resp = client.post(f"/api/v1/join-requests/{req_id}/reject")
    assert resp.status_code == 404


def test_b06_rounds_router_executes_without_require_member_crash() -> None:
    group_id = uuid.uuid4()
    user = _make_user()
    m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=user.user_id,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Rounds Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=user.user_id,
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 4),
        grace_ends_on=date(2026, 12, 6),
        recipient=m,
        version=1,
    )

    session = AsyncMock()
    session.in_transaction = MagicMock(return_value=False)

    r_member = MagicMock()
    r_member.scalar_one_or_none.return_value = m
    r_group = MagicMock()
    r_group.scalar_one_or_none.return_value = group
    r_rounds = MagicMock()
    r_rounds.scalars.return_value.all.return_value = [rnd]
    r_agg = MagicMock()
    r_agg.one.return_value = (1, Decimal("1000.00"), Decimal("0.00"))

    session.execute.side_effect = [r_member, r_group, r_rounds, r_agg]

    with _client_for(user, session) as client:
        resp = client.get(f"/api/v1/groups/{group_id}/rounds")
    assert resp.status_code == 200
    assert resp.json()[0]["round_no"] == 1
    assert resp.json()[0]["total_expected"] == "1000.00"


def test_b18_dashboard_router_works_with_member_context() -> None:
    group_id = uuid.uuid4()
    user = _make_user()
    m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=user.user_id,
        member_no=2,
        display_name="Member",
        role="member",
        status="active",
        payout_position=2,
    )
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Dash Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=uuid.uuid4(),
    )

    session = AsyncMock()
    session.in_transaction = MagicMock(return_value=False)
    r_member = MagicMock()
    r_member.scalar_one_or_none.return_value = m
    r_group = MagicMock()
    r_group.scalar_one_or_none.return_value = group
    r_next_round = MagicMock()
    r_next_round.scalars.return_value.all.return_value = []
    r_own_obs = MagicMock()
    r_own_obs.scalars.return_value.all.return_value = []
    r_payout_round = MagicMock()
    r_payout_round.scalar_one_or_none.return_value = None
    r_receipts = MagicMock()
    r_receipts.all.return_value = []

    session.execute.side_effect = [
        r_member,
        r_group,
        r_next_round,
        r_own_obs,
        r_payout_round,
        r_receipts,
    ]

    with _client_for(user, session) as client:
        resp = client.get(f"/api/v1/groups/{group_id}/dashboard")
    assert resp.status_code == 200
    assert resp.json()["role"] == "member"
    assert resp.json()["own_payout_position"] == 2


def test_b19_audit_log_blocks_reading_other_users_non_group_logs() -> None:
    caller = _make_user()
    other_user_id = uuid.uuid4()
    log = AuditLog(
        id=42,
        group_id=None,
        actor_user_id=other_user_id,
        action="user.update_profile",
        entity_type="user",
        created_at=datetime.now(UTC),
    )

    session = AsyncMock()
    session.in_transaction = MagicMock(return_value=False)
    r_log = MagicMock()
    r_log.scalar_one_or_none.return_value = log
    session.execute.return_value = r_log

    with _client_for(caller, session) as client:
        resp = client.get("/api/v1/audit-logs/42")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_b03_activate_random_draw_assigns_recipients_from_order_key() -> None:
    group_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    treasurer_id = uuid.uuid4()
    m1 = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_id,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    m2 = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=treasurer_id,
        member_no=2,
        display_name="Treasurer",
        role="treasurer",
        status="active",
    )
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Draw Equb",
        status="draft",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 10),
        due_offset_days=0,
        grace_days=0,
        payout_method="random_draw",
        created_by=owner_id,
        version=1,
        created_at=datetime.now(UTC),
    )
    draw = Draw(
        id=uuid.uuid4(),
        group_id=group_id,
        executed_by=owner_id,
        executed_at=datetime.now(UTC),
        result={"order": [str(m2.id), str(m1.id)]},
        result_hash="abc",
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
        voting_required_for_rule_changes=False,
        quorum_percent=50,
        approval_threshold_percent=50,
        allow_member_join_requests=True,
        sms_enabled=False,
        version=1,
    )

    session = AsyncMock()
    session.add = MagicMock()
    r_group = MagicMock()
    r_group.scalar_one_or_none.return_value = group
    r_members = MagicMock()
    r_members.scalars.return_value.all.return_value = [m1, m2]
    r_draw = MagicMock()
    r_draw.scalar_one_or_none.return_value = draw
    r_settings = MagicMock()
    r_settings.scalar_one_or_none.return_value = settings
    session.execute.side_effect = [r_group, r_members, r_draw, r_settings]

    clock = FixedClock(datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    service = GroupService(session, clock=clock)
    await service.activate_group(_make_user(owner_id), group_id)

    added_rounds = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], Round)]
    assert len(added_rounds) == 2
    assert added_rounds[0].recipient_membership_id == m2.id
    assert added_rounds[1].recipient_membership_id == m1.id


@pytest.mark.asyncio
async def test_b04_financial_summary_computes_real_obligation_totals() -> None:
    group_id = uuid.uuid4()
    member_id = uuid.uuid4()
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Summary Equb",
        status="active",
        timezone="Africa/Addis_Ababa",
    )
    member = Membership(
        id=member_id,
        group_id=group_id,
        member_no=1,
        display_name="Hana",
        role="member",
        status="active",
        payout_position=1,
    )
    ob_paid = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=uuid.uuid4(),
        membership_id=member_id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("1000.00"),
        status="paid",
        due_on=date(2026, 11, 1),
        grace_ends_on=date(2026, 11, 3),
    )
    ob_overdue = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=uuid.uuid4(),
        membership_id=member_id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("50.00"),
        verified_amount=Decimal("200.00"),
        status="open",
        due_on=date(2026, 11, 15),
        grace_ends_on=date(2026, 11, 17),
    )

    session = AsyncMock()
    r_mg = MagicMock()
    r_mg.first.return_value = (member, group)
    r_obs = MagicMock()
    r_obs.scalars.return_value.all.return_value = [ob_paid, ob_overdue]
    session.execute.side_effect = [r_mg, r_obs]

    clock = FixedClock(datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    service = MembershipService(session, clock=clock)
    summary = await service.get_financial_summary(member_id)

    assert summary.total_contributions == "1200.00"
    assert summary.total_penalties == "50.00"
    assert summary.outstanding_balance == "850.00"
    assert summary.missed_payments_count == 1

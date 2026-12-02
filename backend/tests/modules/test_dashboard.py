"""Tests for Dashboard module B18 (D03 B18, D08 §2.1)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser
from app.models.group import Group
from app.models.membership import Membership
from app.models.payment import Receipt
from app.models.round import Obligation, Round
from app.modules.dashboard.schemas import (
    MemberDashboardResponse,
    OfficerDashboardResponse,
)
from app.modules.dashboard.service import DashboardService


@pytest.fixture
def sample_group() -> Group:
    return Group(
        id=uuid.uuid4(),
        group_no="EQ-000099",
        name="Dashboard Equb",
        status="active",
        currency="ETB",
        contribution_amount=Decimal("1500.00"),
        rounds_total=5,
        version=1,
    )


@pytest.mark.asyncio
async def test_officer_dashboard_returns_aggregates(sample_group: Group) -> None:
    mock_session = AsyncMock()
    service = DashboardService(mock_session)

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = sample_group

    next_round = Round(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        round_no=1,
        status="open",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        recipient=None,
    )
    next_round_res = MagicMock()
    next_round_res.scalars.return_value.all.return_value = [next_round]

    next_payout_status_res = MagicMock()
    next_payout_status_res.scalar_one_or_none.return_value = "pending"

    tot_res = MagicMock()
    tot_res.scalar.return_value = 5

    act_res = MagicMock()
    act_res.scalar.return_value = 5

    open_round_res = MagicMock()
    open_round_res.scalar_one_or_none.return_value = next_round

    agg_curr = MagicMock()
    agg_curr.one.return_value = (Decimal("7500.00"), Decimal("3000.00"))

    tot_collected_res = MagicMock()
    tot_collected_res.scalar_one.return_value = Decimal("3000.00")

    tot_paid_res = MagicMock()
    tot_paid_res.scalar_one.return_value = Decimal("0.00")

    bal_res = MagicMock()
    bal_res.scalar_one.return_value = Decimal("3000.00")

    out_agg = MagicMock()
    out_agg.one.return_value = (3, Decimal("4500.00"))

    pending_app_res = MagicMock()
    pending_app_res.scalar_one.return_value = 2

    act_logs_res = MagicMock()
    act_logs_res.scalars.return_value.all.return_value = []

    mock_session.execute.side_effect = [
        group_res,
        next_round_res,
        next_payout_status_res,
        tot_res,
        act_res,
        open_round_res,
        agg_curr,
        tot_collected_res,
        tot_paid_res,
        bal_res,
        out_agg,
        pending_app_res,
        act_logs_res,
    ]

    owner_membership = Membership(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        user_id=uuid.uuid4(),
        role="owner",
        status="active",
    )

    resp = await service.get_group_dashboard(sample_group.id, owner_membership)

    assert isinstance(resp, OfficerDashboardResponse)
    assert resp.role == "owner"
    assert resp.total_members == 5
    assert resp.active_members == 5
    assert resp.current_round_no == 1
    assert resp.expected_amount_current_round == Decimal("7500.00")
    assert resp.collected_amount_current_round == Decimal("3000.00")
    assert resp.total_collected == Decimal("3000.00")
    assert resp.total_paid_out == Decimal("0.00")
    assert resp.ledger_balance == Decimal("3000.00")
    assert resp.pending_approvals_count == 2
    assert len(resp.next_three_deadlines) == 1
    assert resp.next_payout is not None
    assert resp.next_payout.status == "pending"
    assert resp.outstanding_count == 3
    assert resp.outstanding_amount == Decimal("4500.00")


@pytest.mark.asyncio
async def test_member_dashboard_returns_personal_stats(sample_group: Group) -> None:
    mock_session = AsyncMock()
    service = DashboardService(mock_session)

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = sample_group

    next_round = Round(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        round_no=1,
        status="open",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        recipient=None,
    )
    next_round_res = MagicMock()
    next_round_res.scalars.return_value.all.return_value = [next_round]

    next_payout_status_res = MagicMock()
    next_payout_status_res.scalar_one_or_none.return_value = None

    member_membership = Membership(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        user_id=uuid.uuid4(),
        role="member",
        status="active",
        payout_position=2,
    )

    own_ob = Obligation(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        round_id=next_round.id,
        membership_id=member_membership.id,
        base_amount=Decimal("1500.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("500.00"),
        status="open",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
    )
    own_obs_res = MagicMock()
    own_obs_res.scalars.return_value.all.return_value = [own_ob]

    payout_round = Round(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        round_no=2,
        status="scheduled",
        due_on=date(2026, 12, 12),
    )
    payout_round_res = MagicMock()
    payout_round_res.scalar_one_or_none.return_value = payout_round

    rec = Receipt(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        payment_id=uuid.uuid4(),
        receipt_no="REC-2026-0001",
        issued_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        issued_by=uuid.uuid4(),
    )
    receipts_res = MagicMock()
    receipts_res.all.return_value = [(rec, Decimal("500.00"))]

    mock_session.execute.side_effect = [
        group_res,
        next_round_res,
        next_payout_status_res,
        own_obs_res,
        payout_round_res,
        receipts_res,
    ]

    resp = await service.get_group_dashboard(sample_group.id, member_membership)

    assert isinstance(resp, MemberDashboardResponse)
    assert resp.role == "member"
    assert resp.own_next_due_date == date(2026, 12, 5)
    assert resp.own_next_due_amount == Decimal("1000.00")
    assert resp.own_outstanding_amount == Decimal("1000.00")
    assert resp.own_payout_position == 2
    assert resp.own_payout_round_no == 2
    assert resp.own_payout_date == date(2026, 12, 12)
    assert len(resp.recent_receipts) == 1
    assert resp.recent_receipts[0].receipt_no == "REC-2026-0001"


@pytest.mark.asyncio
async def test_get_user_overview(sample_group: Group) -> None:
    mock_session = AsyncMock()
    service = DashboardService(mock_session)

    user = CurrentUser(user_id=uuid.uuid4())
    membership = Membership(
        id=uuid.uuid4(),
        group_id=sample_group.id,
        user_id=user.user_id,
        role="member",
        status="active",
    )

    memberships_res = MagicMock()
    memberships_res.all.return_value = [(membership, sample_group)]

    obs_res = MagicMock()
    obs_res.scalars.return_value.all.return_value = []

    unread_res = MagicMock()
    unread_res.scalar_one.return_value = 3

    mock_session.execute.side_effect = [memberships_res, obs_res, unread_res]

    overview = await service.get_user_overview(user)

    assert len(overview.groups) == 1
    item = overview.groups[0]
    assert item.group_id == sample_group.id
    assert item.group_name == sample_group.name
    assert item.role == "member"
    assert item.outstanding_amount == Decimal("0.00")
    assert item.unread_count == 3

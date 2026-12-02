"""Tests for Rounds and Obligations module B06 (D03 B06, D08 §2.1, §2.2)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser
from app.core.errors import AppError, ErrorCode
from app.core.money import derive_payment_state
from app.models.group import Group, GroupSettings
from app.models.membership import Membership
from app.models.round import Obligation, Round
from app.modules.rounds.schemas import RoundCloseRequest
from app.modules.rounds.service import RoundService

# --- Derived Payment State Unit Tests (D06 §2) ---


def test_derive_payment_state_all_cases() -> None:
    due = date(2026, 12, 10)
    grace = date(2026, 12, 15)
    base = Decimal("1000.00")
    penalty = Decimal("50.00")

    # 1. Cancelled
    assert (
        derive_payment_state(
            status="cancelled",
            verified_amount=Decimal("0.00"),
            base_amount=base,
            penalty_amount=penalty,
            due_on=due,
            grace_ends_on=grace,
            today=due,
        )
        == "cancelled"
    )

    # 2. Fully paid
    assert (
        derive_payment_state(
            status="open",
            verified_amount=Decimal("1050.00"),
            base_amount=base,
            penalty_amount=penalty,
            due_on=due,
            grace_ends_on=grace,
            today=date(2026, 12, 20),
        )
        == "paid"
    )

    # 3. Partial (on or before due_on)
    assert (
        derive_payment_state(
            status="open",
            verified_amount=Decimal("500.00"),
            base_amount=base,
            penalty_amount=Decimal("0.00"),
            due_on=due,
            grace_ends_on=grace,
            today=due,
        )
        == "partial"
    )

    # 4. Pending (0 verified, on or before due_on)
    assert (
        derive_payment_state(
            status="open",
            verified_amount=Decimal("0.00"),
            base_amount=base,
            penalty_amount=Decimal("0.00"),
            due_on=due,
            grace_ends_on=grace,
            today=date(2026, 12, 5),
        )
        == "pending"
    )

    # 5. Late (today > due_on and today <= grace_ends_on)
    assert (
        derive_payment_state(
            status="open",
            verified_amount=Decimal("0.00"),
            base_amount=base,
            penalty_amount=Decimal("0.00"),
            due_on=due,
            grace_ends_on=grace,
            today=date(2026, 12, 12),
        )
        == "late"
    )

    # 6. Overdue (today > grace_ends_on)
    assert (
        derive_payment_state(
            status="open",
            verified_amount=Decimal("0.00"),
            base_amount=base,
            penalty_amount=Decimal("0.00"),
            due_on=due,
            grace_ends_on=grace,
            today=date(2026, 12, 16),
        )
        == "overdue"
    )


# --- Service Tests ---


@pytest.fixture
def active_group() -> Group:
    return Group(
        id=uuid.uuid4(),
        group_no="EQ-000010",
        name="Active Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("2000.00"),
        frequency="weekly",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        due_offset_days=3,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=uuid.uuid4(),
        version=1,
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def group_settings(active_group: Group) -> GroupSettings:
    return GroupSettings(
        group_id=active_group.id,
        penalty_enabled=True,
        penalty_type="fixed",
        penalty_value=Decimal("50.00"),
        penalty_cap=Decimal("200.00"),
        allow_partial_payments=True,
        payout_requires_full_collection=True,
        version=1,
    )


@pytest.fixture
def scheduled_rounds(active_group: Group) -> list[Round]:
    return [
        Round(
            id=uuid.uuid4(),
            group_id=active_group.id,
            round_no=1,
            status="scheduled",
            opens_on=date(2026, 12, 1),
            due_on=date(2026, 12, 4),
            grace_ends_on=date(2026, 12, 6),
            version=1,
        ),
        Round(
            id=uuid.uuid4(),
            group_id=active_group.id,
            round_no=2,
            status="scheduled",
            opens_on=date(2026, 12, 8),
            due_on=date(2026, 12, 11),
            grace_ends_on=date(2026, 12, 13),
            version=1,
        ),
    ]


@pytest.fixture
def members(active_group: Group) -> list[Membership]:
    now = datetime.now(UTC)
    return [
        Membership(
            id=uuid.uuid4(),
            group_id=active_group.id,
            user_id=active_group.created_by,
            member_no=1,
            display_name="Member One",
            role="owner",
            status="active",
            version=1,
            created_at=now,
        ),
        Membership(
            id=uuid.uuid4(),
            group_id=active_group.id,
            user_id=uuid.uuid4(),
            member_no=2,
            display_name="Member Two",
            role="member",
            status="suspended",
            version=1,
            created_at=now,
        ),
    ]


@pytest.mark.asyncio
async def test_open_due_rounds_creates_obligations_and_snapshots_rules(
    active_group: Group,
    group_settings: GroupSettings,
    scheduled_rounds: list[Round],
    members: list[Membership],
) -> None:
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    service = RoundService(mock_session)

    # Group query
    groups_res = MagicMock()
    groups_res.scalars.return_value.all.return_value = [active_group]

    # Scheduled rounds due on Dec 1 (only round 1)
    rounds_res = MagicMock()
    rounds_res.scalars.return_value.all.return_value = [scheduled_rounds[0]]

    # Settings query
    settings_res = MagicMock()
    settings_res.scalar_one_or_none.return_value = group_settings

    # Members query
    members_res = MagicMock()
    members_res.scalars.return_value.all.return_value = members

    # Existing obligations query (empty)
    existing_ob_res = MagicMock()
    existing_ob_res.scalar_one_or_none.return_value = None

    # Aggregate query for round response
    agg_res = MagicMock()
    agg_res.one.return_value = (2, Decimal("4000.00"), Decimal("0.00"))

    mock_session.execute.side_effect = [
        groups_res,
        rounds_res,
        settings_res,
        members_res,
        existing_ob_res,  # for member 1
        existing_ob_res,  # for member 2
        agg_res,
    ]

    opened = await service.open_due_rounds(
        group_id=active_group.id,
        as_of_date=date(2026, 12, 1),
    )

    assert len(opened) == 1
    r = scheduled_rounds[0]
    assert r.status == "open"
    assert r.rules_snapshot is not None
    assert r.rules_snapshot["penalty_enabled"] is True
    assert r.rules_snapshot["contribution_amount"] == "2000.00"
    assert mock_session.add.call_count == 2  # 2 obligations added


@pytest.mark.asyncio
async def test_close_round_requires_override_when_unpaid(
    active_group: Group,
    scheduled_rounds: list[Round],
) -> None:
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    service = RoundService(mock_session)

    round_item = scheduled_rounds[0]
    round_item.status = "open"

    round_res = MagicMock()
    round_res.scalar_one_or_none.return_value = round_item

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = active_group

    # Unpaid obligation
    unpaid_ob = Obligation(
        id=uuid.uuid4(),
        group_id=active_group.id,
        round_id=round_item.id,
        membership_id=uuid.uuid4(),
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 12, 4),
        grace_ends_on=date(2026, 12, 6),
    )
    obs_res = MagicMock()
    obs_res.scalars.return_value.all.return_value = [unpaid_ob]

    mock_session.execute.side_effect = [round_res, group_res, obs_res]

    user = CurrentUser(user_id=active_group.created_by)

    # Closing without override must raise APPROVAL_REQUIRED
    req_no_override = RoundCloseRequest(override=False)
    with pytest.raises(AppError) as exc_info:
        await service.close_round(round_item.id, user, req_no_override)
    assert exc_info.value.code == ErrorCode.APPROVAL_REQUIRED

    # Closing with override succeeds (no pending/approved payout blocking)
    no_payout_res = MagicMock()
    no_payout_res.scalar_one_or_none.return_value = None
    agg_res = MagicMock()
    agg_res.one.return_value = (1, Decimal("1000.00"), Decimal("0.00"))
    mock_session.execute.side_effect = [round_res, group_res, obs_res, no_payout_res, agg_res]

    req_override = RoundCloseRequest(override=True, override_reason="Special agreement")
    closed = await service.close_round(round_item.id, user, req_override)

    assert closed.status == "closed"
    assert round_item.close_override is True

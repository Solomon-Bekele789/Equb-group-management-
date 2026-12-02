"""Tests for Payout Order and Random Draws B05 (D03 B05, D08 §2.1)."""

import hashlib
import json
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser
from app.core.errors import AppError, ErrorCode
from app.models.draw import Draw
from app.models.group import Group
from app.models.membership import Membership
from app.modules.groups.schemas import PayoutOrderUpdateRequest
from app.modules.groups.service import GroupService


@pytest.fixture
def test_group() -> Group:
    return Group(
        id=uuid.uuid4(),
        group_no="EQ-000001",
        name="Test Draw Equb",
        status="draft",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        due_offset_days=0,
        grace_days=0,
        payout_method="fixed_rotation",
        created_by=uuid.uuid4(),
        version=1,
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def active_members(test_group: Group) -> list[Membership]:
    now = datetime.now(UTC)
    return [
        Membership(
            id=uuid.uuid4(),
            group_id=test_group.id,
            user_id=test_group.created_by,
            member_no=1,
            display_name="Owner Abebe",
            phone="+251911000001",
            role="owner",
            status="active",
            version=1,
            created_at=now,
        ),
        Membership(
            id=uuid.uuid4(),
            group_id=test_group.id,
            user_id=uuid.uuid4(),
            member_no=2,
            display_name="Member Kebede",
            phone="+251911000002",
            role="member",
            status="active",
            version=1,
            created_at=now,
        ),
        Membership(
            id=uuid.uuid4(),
            group_id=test_group.id,
            user_id=uuid.uuid4(),
            member_no=3,
            display_name="Member Almaz",
            phone="+251911000003",
            role="member",
            status="active",
            version=1,
            created_at=now,
        ),
    ]


@pytest.mark.asyncio
async def test_set_payout_order_success(
    test_group: Group, active_members: list[Membership]
) -> None:
    mock_session = AsyncMock()
    service = GroupService(mock_session)

    # Mock get group
    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = test_group
    # Mock active members
    members_res = MagicMock()
    members_res.scalars.return_value.all.return_value = active_members

    caller_res = MagicMock()
    caller_res.scalar_one.return_value = active_members[0]

    mock_session.execute.side_effect = [
        group_res,  # _get_group
        members_res,  # active members for set
        caller_res,  # caller membership
        group_res,  # _get_group in get_payout_order
        members_res,  # active members in get_payout_order
    ]

    owner_user = CurrentUser(
        user_id=test_group.created_by,
        email="owner@example.com",
        display_name="Owner Abebe",
    )

    req_order = [active_members[2].id, active_members[0].id, active_members[1].id]
    req = PayoutOrderUpdateRequest(member_ids=req_order)

    resp = await service.set_payout_order(test_group.id, owner_user, req)

    assert resp.is_complete is True
    assert active_members[2].payout_position == 1
    assert active_members[0].payout_position == 2
    assert active_members[1].payout_position == 3


@pytest.mark.asyncio
async def test_set_payout_order_rejects_duplicates(
    test_group: Group, active_members: list[Membership]
) -> None:
    mock_session = AsyncMock()
    service = GroupService(mock_session)

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = test_group
    members_res = MagicMock()
    members_res.scalars.return_value.all.return_value = active_members

    mock_session.execute.side_effect = [group_res, members_res]

    owner_user = CurrentUser(user_id=test_group.created_by)
    # Duplicate member_ids
    bad_req = PayoutOrderUpdateRequest(
        member_ids=[active_members[0].id, active_members[0].id, active_members[1].id]
    )

    with pytest.raises(AppError) as exc_info:
        await service.set_payout_order(test_group.id, owner_user, bad_req)
    assert exc_info.value.code == ErrorCode.VALIDATION_ERROR


@pytest.mark.asyncio
async def test_set_payout_order_blocked_after_activation(
    test_group: Group, active_members: list[Membership]
) -> None:
    mock_session = AsyncMock()
    service = GroupService(mock_session)

    test_group.status = "active"
    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = test_group
    mock_session.execute.return_value = group_res

    owner_user = CurrentUser(user_id=test_group.created_by)
    req = PayoutOrderUpdateRequest(member_ids=[m.id for m in active_members])

    with pytest.raises(AppError) as exc_info:
        await service.set_payout_order(test_group.id, owner_user, req)
    assert exc_info.value.code == ErrorCode.INVALID_STATE_TRANSITION


@pytest.mark.asyncio
async def test_execute_random_draw_success(
    test_group: Group, active_members: list[Membership]
) -> None:
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    service = GroupService(mock_session)

    test_group.payout_method = "random_draw"

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = test_group

    draw_res = MagicMock()
    draw_res.scalar_one_or_none.return_value = None  # No existing draw

    members_res = MagicMock()
    members_res.scalars.return_value.all.return_value = active_members

    mock_session.execute.side_effect = [group_res, draw_res, members_res]

    owner_user = CurrentUser(user_id=test_group.created_by)

    draw_resp = await service.execute_draw(test_group.id, owner_user)

    assert draw_resp.group_id == test_group.id
    assert draw_resp.executed_by == owner_user.user_id
    assert len(draw_resp.result["order"]) == 3

    # Check hash match
    canonical_json = json.dumps(draw_resp.result["order"], separators=(",", ":"))
    expected_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    assert draw_resp.result_hash == expected_hash

    # Check that memberships got positions 1, 2, 3
    positions = sorted([m.payout_position for m in active_members])
    assert positions == [1, 2, 3]


@pytest.mark.asyncio
async def test_execute_random_draw_runs_once(
    test_group: Group, active_members: list[Membership]
) -> None:
    mock_session = AsyncMock()
    service = GroupService(mock_session)

    test_group.payout_method = "random_draw"

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = test_group

    existing_draw = Draw(
        id=uuid.uuid4(),
        group_id=test_group.id,
        executed_by=uuid.uuid4(),
        executed_at=datetime.now(UTC),
        result={"order": []},
        result_hash="abc",
    )
    draw_res = MagicMock()
    draw_res.scalar_one_or_none.return_value = existing_draw

    mock_session.execute.side_effect = [group_res, draw_res]

    owner_user = CurrentUser(user_id=test_group.created_by)

    with pytest.raises(AppError) as exc_info:
        await service.execute_draw(test_group.id, owner_user)
    assert exc_info.value.code == ErrorCode.DRAW_ALREADY_DONE


def test_random_draw_statistical_uniformity() -> None:
    import secrets

    rng = secrets.SystemRandom()
    members = ["A", "B", "C"]
    first_position_counts = {"A": 0, "B": 0, "C": 0}

    trials = 600
    for _ in range(trials):
        shuffled = list(members)
        rng.shuffle(shuffled)
        first_position_counts[shuffled[0]] += 1

    # In 600 trials with 3 items, expected ~200 each.
    # Allow reasonable statistical tolerance (140 to 260)
    for m in members:
        assert 140 <= first_position_counts[m] <= 260

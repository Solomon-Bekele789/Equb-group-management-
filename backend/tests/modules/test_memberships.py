"""Tests for Memberships module B04 (D03 B04, D08 §2.1, §2.2)."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser
from app.core.errors import AppError, ErrorCode
from app.models.group import Group
from app.models.membership import Membership
from app.modules.memberships.schemas import (
    MemberRegisterRequest,
    MemberReplaceRequest,
    MemberUpdateRequest,
)
from app.modules.memberships.service import MembershipService


@pytest.fixture
def test_officer() -> CurrentUser:
    return CurrentUser(
        user_id=uuid.uuid4(),
        email="officer@example.com",
        phone="+251911111111",
        display_name="Officer User",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=None,
    )


@pytest.mark.asyncio
async def test_register_member_enforces_group_member_limit(
    test_officer: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Small Equb",
        rounds_total=2,
        status="draft",
        created_by=test_officer.user_id,
    )

    group_res = MagicMock()
    group_res.scalar_one_or_none.return_value = group

    # Already has 2 members
    count_res = MagicMock()
    count_res.scalar.return_value = 2

    mock_session.execute.side_effect = [group_res, count_res]

    service = MembershipService(mock_session)
    with pytest.raises(AppError) as exc_info:
        await service.register_member(
            test_officer,
            group_id,
            MemberRegisterRequest(display_name="Extra Member"),
        )

    assert exc_info.value.code == ErrorCode.MEMBER_LIMIT_REACHED


@pytest.mark.asyncio
async def test_phone_number_masked_for_regular_members(
    test_officer: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()
    other_user_id = uuid.uuid4()

    member = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=other_user_id,
        member_no=2,
        display_name="Secret Phone Member",
        phone="+251922334455",
        role="member",
        status="active",
        version=1,
        created_at=datetime.now(UTC),
    )

    query_res = MagicMock()
    query_res.scalars.return_value.all.return_value = [member]
    mock_session.execute.return_value = query_res

    service = MembershipService(mock_session)

    # 1. Regular member caller -> phone is masked (None)
    members_view_m = await service.list_members(
        group_id=group_id,
        caller_role="member",
        caller_user_id=test_officer.user_id,
    )
    assert members_view_m[0].phone is None

    # 2. Officer caller -> phone is visible
    members_view_o = await service.list_members(
        group_id=group_id,
        caller_role="owner",
        caller_user_id=test_officer.user_id,
    )
    assert members_view_o[0].phone == "+251922334455"


@pytest.mark.asyncio
async def test_update_member_blocks_changing_last_active_owner(
    test_officer: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()
    member = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=test_officer.user_id,
        member_no=1,
        display_name="Sole Owner",
        role="owner",
        status="active",
        version=1,
        created_at=datetime.now(UTC),
    )

    member_res = MagicMock()
    member_res.scalar_one_or_none.return_value = member

    # No other owners
    other_owners_res = MagicMock()
    other_owners_res.scalar.return_value = 0

    mock_session.execute.side_effect = [member_res, other_owners_res]

    service = MembershipService(mock_session)
    with pytest.raises(AppError) as exc_info:
        await service.update_member(
            test_officer,
            member.id,
            MemberUpdateRequest(role="member", version=1),
            caller_role="owner",
        )

    assert exc_info.value.code == ErrorCode.RULE_VIOLATION
    assert "last active owner" in exc_info.value.message


@pytest.mark.asyncio
async def test_replace_member_takes_over_payout_position(
    test_officer: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    group_id = uuid.uuid4()
    old_member = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        member_no=2,
        display_name="Old Member",
        role="member",
        status="active",
        payout_position=3,
        version=1,
        created_at=datetime.now(UTC),
    )

    old_res = MagicMock()
    old_res.scalar_one_or_none.return_value = old_member

    non_sched_res = MagicMock()
    non_sched_res.scalar_one_or_none.return_value = None

    max_no_res = MagicMock()
    max_no_res.scalar.return_value = 5

    sched_rounds_res = MagicMock()
    sched_rounds_res.scalars.return_value.all.return_value = []

    open_obs_res = MagicMock()
    open_obs_res.scalars.return_value.all.return_value = []

    mock_session.execute.side_effect = [
        old_res,
        non_sched_res,
        max_no_res,
        sched_rounds_res,
        open_obs_res,
    ]

    service = MembershipService(mock_session)
    req = MemberReplaceRequest(
        new_display_name="Replacement Member",
        new_phone="+251933445566",
        transfer_arrears=True,
    )

    res = await service.replace_member(test_officer, old_member.id, req)
    assert res.payout_position == 3
    assert old_member.status == "left"
    assert old_member.payout_position is None
    assert res.member_no == 6

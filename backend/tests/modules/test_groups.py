"""Tests for Groups and Settings module B03 (D03 B03, D08 §2.1, §2.2)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.errors import AppError, ErrorCode
from app.main import create_app
from app.models.approval import ApprovalPolicy
from app.models.group import Group, GroupCounter, GroupSettings
from app.models.membership import Membership
from app.modules.groups.router import get_group_service
from app.modules.groups.schemas import (
    ApprovalPoliciesUpdateRequest,
    ApprovalPolicyItem,
    GroupCreateRequest,
    GroupSettingsUpdateRequest,
    GroupUpdateRequest,
)
from app.modules.groups.service import GroupService


@pytest.fixture
def owner_user() -> CurrentUser:
    return CurrentUser(
        user_id=uuid.uuid4(),
        email="owner@example.com",
        phone="+251911000001",
        display_name="Group Owner",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=None,
    )


@pytest.fixture
def mock_service() -> MagicMock:
    return MagicMock(spec=GroupService)


@pytest.fixture
def client(owner_user: CurrentUser, mock_service: MagicMock) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: owner_user
    app.dependency_overrides[get_group_service] = lambda: mock_service
    return TestClient(app)


def test_create_group_schema_validation(client: TestClient) -> None:
    # Missing interval_days for custom_days frequency
    response = client.post(
        "/api/v1/groups",
        json={
            "name": "My Equb",
            "contribution_amount": "1000.00",
            "frequency": "custom_days",
            "rounds_total": 5,
            "start_date": "2026-11-01",
            "payout_method": "fixed_rotation",
        },
    )
    assert response.status_code == 422


def test_create_group_endpoint_success(
    client: TestClient, owner_user: CurrentUser, mock_service: MagicMock
) -> None:
    group_id = uuid.uuid4()
    now = datetime.now(UTC)

    mock_service.create_group = AsyncMock(
        return_value={
            "id": group_id,
            "group_no": "EQ-000001",
            "name": "Bole Friends",
            "description": None,
            "status": "draft",
            "currency": "ETB",
            "timezone": "Africa/Addis_Ababa",
            "contribution_amount": Decimal("1000.00"),
            "frequency": "weekly",
            "interval_days": None,
            "schedule_calendar": "gregorian",
            "rounds_total": 10,
            "start_date": date(2026, 11, 1),
            "due_offset_days": 1,
            "grace_days": 2,
            "payout_method": "fixed_rotation",
            "created_by": owner_user.user_id,
            "version": 1,
            "created_at": now.isoformat(),
            "settings": None,
        }
    )

    response = client.post(
        "/api/v1/groups",
        json={
            "name": "Bole Friends",
            "contribution_amount": "1000.00",
            "frequency": "weekly",
            "rounds_total": 10,
            "start_date": "2026-11-01",
            "due_offset_days": 1,
            "grace_days": 2,
            "payout_method": "fixed_rotation",
        },
    )
    assert response.status_code == 200
    assert response.json()["group_no"] == "EQ-000001"


# ---- Service Level Logic Tests -------------------------------------------


@pytest.mark.asyncio
async def test_service_create_group_allocates_counter_and_owner_member(
    owner_user: CurrentUser,
) -> None:
    mock_session = AsyncMock()

    # Counter query returns counter 5
    counter = GroupCounter(id=1, last_group_no=5)
    counter_result = MagicMock()
    counter_result.scalar_one_or_none.return_value = counter
    mock_session.execute.return_value = counter_result

    service = GroupService(mock_session)
    req = GroupCreateRequest(
        name="Test Equb",
        contribution_amount=Decimal("5000.00"),
        frequency="weekly",
        rounds_total=10,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
    )

    res = await service.create_group(owner_user, req)
    assert res.group_no == "EQ-000006"
    assert counter.last_group_no == 6
    # Verify group, settings, 10 policies, and membership were added
    assert mock_session.add.call_count == 13  # 1 group + 1 settings + 10 approval policies + 1 member


@pytest.mark.asyncio
async def test_activate_group_precondition_member_count_mismatch(
    owner_user: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Equb 1",
        status="draft",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        rounds_total=10,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=owner_user.user_id,
        timezone="Africa/Addis_Ababa",
        version=1,
    )
    group_result = MagicMock()
    group_result.scalar_one_or_none.return_value = group

    # Only 1 member instead of 10
    members_result = MagicMock()
    members_result.scalars.return_value.all.return_value = [
        Membership(
            id=uuid.uuid4(),
            group_id=group_id,
            user_id=owner_user.user_id,
            role="owner",
            status="active",
            member_no=1,
            payout_position=1,
        )
    ]

    mock_session.execute.side_effect = [group_result, members_result]

    service = GroupService(mock_session)
    with pytest.raises(AppError) as exc_info:
        await service.activate_group(owner_user, group_id)

    assert exc_info.value.code == ErrorCode.RULE_VIOLATION
    assert any(d.issue_key == "errors.activation.memberCountMismatch" for d in exc_info.value.details)


@pytest.mark.asyncio
async def test_update_group_rejects_schedule_dates_after_activation(
    owner_user: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Active Equb",
        status="active",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        rounds_total=5,
        start_date=date(2026, 11, 1),
        payout_method="fixed_rotation",
        created_by=owner_user.user_id,
        timezone="Africa/Addis_Ababa",
        version=1,
    )
    group_result = MagicMock()
    group_result.scalar_one_or_none.return_value = group
    mock_session.execute.return_value = group_result

    service = GroupService(mock_session)
    req = GroupUpdateRequest(
        start_date=date(2026, 11, 15),
        version=1,
    )

    with pytest.raises(AppError) as exc_info:
        await service.update_group(owner_user, group_id, req)

    assert exc_info.value.code == ErrorCode.RULE_VIOLATION
    assert "immutable after group activation" in exc_info.value.message

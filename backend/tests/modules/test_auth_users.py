"""Tests for Auth and Users module B02 (D03 B02, D08 §2.1, §2.2)."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.errors import AppError, ErrorCode
from app.main import create_app
from app.models.user import User
from app.modules.auth_users.router import get_user_service
from app.modules.auth_users.schemas import (
    UserUpdateRequest,
)
from app.modules.auth_users.service import UserService


@pytest.fixture
def test_user() -> CurrentUser:
    return CurrentUser(
        user_id=uuid.uuid4(),
        email="solomon@example.com",
        phone="+251911223344",
        display_name="Solomon Bekele",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=None,
    )


@pytest.fixture
def mock_service() -> MagicMock:
    service = MagicMock(spec=UserService)
    return service


@pytest.fixture
def client(test_user: CurrentUser, mock_service: MagicMock) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: test_user
    app.dependency_overrides[get_user_service] = lambda: mock_service
    return TestClient(app)


# ---- Router / Endpoint Tests ---------------------------------------------


def test_get_me_success(
    client: TestClient, test_user: CurrentUser, mock_service: MagicMock
) -> None:
    now = datetime.now(UTC)
    mock_service.get_me = AsyncMock(
        return_value={
            "id": test_user.user_id,
            "display_name": test_user.display_name,
            "email": test_user.email,
            "phone": test_user.phone,
            "phone_verified": True,
            "language": test_user.language,
            "calendar": test_user.calendar,
            "avatar_url": None,
            "is_platform_admin": False,
            "created_at": now.isoformat(),
        }
    )

    response = client.get("/api/v1/me")
    assert response.status_code == 200
    data = response.json()
    assert data["display_name"] == "Solomon Bekele"
    assert data["email"] == "solomon@example.com"
    assert data["phone"] == "+251911223344"


def test_patch_me_validation_error_on_invalid_phone(client: TestClient) -> None:
    response = client.patch("/api/v1/me", json={"phone": "invalid-phone-number"})
    assert response.status_code == 422
    data = response.json()
    assert data["code"] == "VALIDATION_ERROR"


def test_patch_me_validation_error_on_short_display_name(client: TestClient) -> None:
    response = client.patch("/api/v1/me", json={"display_name": "x"})
    assert response.status_code == 422
    data = response.json()
    assert data["code"] == "VALIDATION_ERROR"


def test_patch_me_success(
    client: TestClient, test_user: CurrentUser, mock_service: MagicMock
) -> None:
    now = datetime.now(UTC)
    mock_service.update_me = AsyncMock(
        return_value={
            "id": test_user.user_id,
            "display_name": "Solomon Updated",
            "email": test_user.email,
            "phone": "+251911998877",
            "phone_verified": False,
            "language": "am",
            "calendar": "ethiopian",
            "avatar_url": None,
            "is_platform_admin": False,
            "created_at": now.isoformat(),
        }
    )

    response = client.patch(
        "/api/v1/me",
        json={
            "display_name": "Solomon Updated",
            "phone": "+251911998877",
            "language": "am",
            "calendar": "ethiopian",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["display_name"] == "Solomon Updated"
    assert data["language"] == "am"
    assert data["calendar"] == "ethiopian"


def test_get_my_groups(client: TestClient, mock_service: MagicMock) -> None:
    group_id = uuid.uuid4()
    mock_service.get_my_groups = AsyncMock(
        return_value=[
            {
                "group_id": group_id,
                "group_no": "EQ-000001",
                "group_name": "Bole Friends Equb",
                "role": "owner",
                "status": "active",
                "member_no": 1,
                "payout_position": 1,
            }
        ]
    )

    response = client.get("/api/v1/me/groups")
    assert response.status_code == 200
    groups = response.json()
    assert len(groups) == 1
    assert groups[0]["group_no"] == "EQ-000001"
    assert groups[0]["role"] == "owner"


def test_register_device(client: TestClient, mock_service: MagicMock) -> None:
    now = datetime.now(UTC)
    mock_service.register_device = AsyncMock(
        return_value={
            "id": uuid.uuid4(),
            "platform": "android",
            "token": "fcm-token-xyz",
            "app_version": "1.0.0",
            "last_seen_at": now.isoformat(),
            "created_at": now.isoformat(),
        }
    )

    response = client.post(
        "/api/v1/me/devices",
        json={"platform": "android", "token": "fcm-token-xyz", "app_version": "1.0.0"},
    )
    assert response.status_code == 200
    assert response.json()["platform"] == "android"


def test_revoke_device(client: TestClient, mock_service: MagicMock) -> None:
    mock_service.revoke_device = AsyncMock(return_value=None)
    response = client.delete("/api/v1/me/devices/fcm-token-xyz")
    assert response.status_code == 204


def test_get_notification_preferences(client: TestClient, mock_service: MagicMock) -> None:
    mock_service.get_notification_preferences = AsyncMock(
        return_value={
            "preferences": [
                {"category": "contribution_reminder", "push": True, "sms": False, "in_app": True}
            ]
        }
    )
    response = client.get("/api/v1/me/notification-preferences")
    assert response.status_code == 200
    assert len(response.json()["preferences"]) == 1


def test_delete_me_account(client: TestClient, mock_service: MagicMock) -> None:
    mock_service.delete_account = AsyncMock(return_value=None)
    response = client.delete("/api/v1/me")
    assert response.status_code == 204


# ---- Service Logic Tests -------------------------------------------------


@pytest.mark.asyncio
async def test_update_me_resets_phone_verified_on_phone_change(test_user: CurrentUser) -> None:
    mock_session = AsyncMock()
    user_model = User(
        id=test_user.user_id,
        display_name=test_user.display_name,
        email=test_user.email,
        phone=test_user.phone,
        phone_verified=True,
        language=test_user.language,
        calendar=test_user.calendar,
        is_platform_admin=False,
        created_at=datetime.now(UTC),
    )

    # First query for user, second for unique phone check
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = user_model

    phone_check_result = MagicMock()
    phone_check_result.scalar_one_or_none.return_value = None

    mock_session.execute.side_effect = [user_result, phone_check_result]

    service = UserService(mock_session)
    await service.update_me(test_user, UserUpdateRequest(phone="+251922334455"))

    assert user_model.phone == "+251922334455"
    assert not user_model.phone_verified


@pytest.mark.asyncio
async def test_delete_account_blocked_for_sole_owner_of_active_group(
    test_user: CurrentUser,
) -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()

    # User is owner in group_id
    owner_memberships_result = MagicMock()
    owner_memberships_result.scalars.return_value.all.return_value = [group_id]

    # No other owners in that group
    count_result = MagicMock()
    count_result.scalar.return_value = 0

    mock_session.execute.side_effect = [owner_memberships_result, count_result]

    service = UserService(mock_session)
    with pytest.raises(AppError) as exc_info:
        await service.delete_account(test_user)

    assert exc_info.value.code == ErrorCode.RULE_VIOLATION
    assert "sole owner" in exc_info.value.message

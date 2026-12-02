"""Tests for unified auth and RBAC dependencies (D03 B01, D07 §2, §4, §7)."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import (
    CurrentUser,
    MemberContext,
    check_roles,
    get_current_user,
    require_platform_admin,
    require_recent_auth,
)
from app.core.clock import FixedClock
from app.core.errors import AppError, ErrorCode
from app.core.security import AuthMethod, TokenClaims


def test_current_user_disabled_property() -> None:
    user = CurrentUser(
        user_id=uuid.uuid4(),
        email="test@example.com",
        phone=None,
        display_name="Tester",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=None,
    )
    assert not user.is_disabled

    disabled_user = CurrentUser(
        user_id=uuid.uuid4(),
        email="test@example.com",
        phone=None,
        display_name="Tester",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=datetime.now(UTC),
    )
    assert disabled_user.is_disabled


@pytest.mark.asyncio
async def test_get_current_user_auto_provisions_from_token_claims() -> None:
    uid = uuid.uuid4()
    claims = TokenClaims(
        user_id=uid,
        email="abebe@example.com",
        phone="+251911223344",
        is_platform_admin=False,
        assurance_level="aal1",
        auth_methods=[AuthMethod(method="password", timestamp=1700000000)],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    not_found = MagicMock()
    not_found.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = not_found

    user = await get_current_user(claims, mock_session)
    assert user.user_id == uid
    assert user.email == "abebe@example.com"
    assert user.display_name == "abebe@example.com"
    assert mock_session.add.call_count == 1


@pytest.mark.asyncio
async def test_get_current_user_blocks_disabled_account() -> None:
    from app.models.user import User

    uid = uuid.uuid4()
    claims = TokenClaims(
        user_id=uid,
        email="disabled@example.com",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_user = User(
        id=uid,
        display_name="Disabled",
        email="disabled@example.com",
        disabled_at=datetime.now(UTC),
    )

    mock_session = AsyncMock()
    found = MagicMock()
    found.scalar_one_or_none.return_value = db_user
    mock_session.execute.return_value = found

    with pytest.raises(AppError) as exc_info:
        await get_current_user(claims, mock_session)
    assert exc_info.value.code == ErrorCode.AUTH_ACCOUNT_DISABLED


def test_check_roles_allows_matching_role() -> None:
    user = CurrentUser(user_id=uuid.uuid4())
    ctx = MemberContext(
        user=user,
        membership_id=uuid.uuid4(),
        group_id=uuid.uuid4(),
        role="owner",
        status="active",
        member_no=1,
        payout_position=1,
    )
    check_roles(ctx, {"owner", "treasurer"})


def test_check_roles_rejects_non_matching_role() -> None:
    user = CurrentUser(user_id=uuid.uuid4())
    ctx = MemberContext(
        user=user,
        membership_id=uuid.uuid4(),
        group_id=uuid.uuid4(),
        role="member",
        status="active",
        member_no=2,
        payout_position=2,
    )
    with pytest.raises(AppError) as exc_info:
        check_roles(ctx, {"owner", "treasurer"})
    assert exc_info.value.code == ErrorCode.AUTH_FORBIDDEN


def test_require_recent_auth_enforces_10_minute_window() -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    fresh_user = CurrentUser(
        user_id=uuid.uuid4(),
        auth_methods=[AuthMethod(method="password", timestamp=int(now.timestamp()) - 300)],
    )
    require_recent_auth(fresh_user, clock)

    stale_user = CurrentUser(
        user_id=uuid.uuid4(),
        auth_methods=[AuthMethod(method="password", timestamp=int(now.timestamp()) - 601)],
    )
    with pytest.raises(AppError) as exc_info:
        require_recent_auth(stale_user, clock)
    assert exc_info.value.code == ErrorCode.AUTH_REAUTH_REQUIRED


def test_require_platform_admin_enforces_aal2() -> None:
    non_admin = CurrentUser(user_id=uuid.uuid4(), is_platform_admin=False, assurance_level="aal2")
    with pytest.raises(AppError) as exc1:
        require_platform_admin(non_admin)
    assert exc1.value.code == ErrorCode.AUTH_FORBIDDEN

    admin_no_mfa = CurrentUser(user_id=uuid.uuid4(), is_platform_admin=True, assurance_level="aal1")
    with pytest.raises(AppError) as exc2:
        require_platform_admin(admin_no_mfa)
    assert exc2.value.code == ErrorCode.MFA_REQUIRED

    admin_mfa = CurrentUser(user_id=uuid.uuid4(), is_platform_admin=True, assurance_level="aal2")
    require_platform_admin(admin_mfa)

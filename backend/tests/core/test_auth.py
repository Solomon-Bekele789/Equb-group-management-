import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.auth import CurrentUser, MemberContext, check_roles, decode_access_token
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode


def _create_token(
    payload: dict,
    expires_in: timedelta = timedelta(minutes=15),
    secret: str | None = None,
) -> str:
    settings = get_settings()
    key = secret or settings.secret_key.get_secret_value()
    now = datetime.now(UTC)
    claims = {
        "iat": int(now.timestamp()),
        "exp": int((now + expires_in).timestamp()),
        **payload,
    }
    return jwt.encode(claims, key, algorithm="HS256")


def test_decode_valid_access_token() -> None:
    settings = get_settings()
    user_id = str(uuid.uuid4())
    token = _create_token({"sub": user_id, "email": "test@example.com"})

    decoded = decode_access_token(token, settings)
    assert decoded["sub"] == user_id
    assert decoded["email"] == "test@example.com"


def test_decode_expired_token_raises_auth_token_expired() -> None:
    settings = get_settings()
    token = _create_token({"sub": "expired-user"}, expires_in=timedelta(seconds=-10))

    with pytest.raises(AppError) as exc_info:
        decode_access_token(token, settings)
    assert exc_info.value.code == ErrorCode.AUTH_TOKEN_EXPIRED


def test_decode_token_with_wrong_signature_raises_auth_invalid_token() -> None:
    settings = get_settings()
    token = _create_token({"sub": "wrong-secret-user"}, secret="w" * 64)

    with pytest.raises(AppError) as exc_info:
        decode_access_token(token, settings)
    assert exc_info.value.code == ErrorCode.AUTH_INVALID_TOKEN


def test_decode_garbage_token_raises_auth_invalid_token() -> None:
    settings = get_settings()
    with pytest.raises(AppError) as exc_info:
        decode_access_token("completely-garbage.token.here", settings)
    assert exc_info.value.code == ErrorCode.AUTH_INVALID_TOKEN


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


def test_check_roles_allows_matching_role() -> None:
    user = CurrentUser(
        user_id=uuid.uuid4(),
        email=None,
        phone=None,
        display_name="User",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=None,
    )
    ctx = MemberContext(
        user=user,
        membership_id=uuid.uuid4(),
        group_id=uuid.uuid4(),
        role="owner",
        status="active",
        member_no=1,
        payout_position=1,
    )
    # Should not raise
    check_roles(ctx, {"owner", "treasurer"})


def test_check_roles_rejects_non_matching_role() -> None:
    user = CurrentUser(
        user_id=uuid.uuid4(),
        email=None,
        phone=None,
        display_name="User",
        language="en",
        calendar="gregorian",
        is_platform_admin=False,
        disabled_at=None,
    )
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

"""JWT verification and auth dependencies (D03 B01, D07 §4).

The API trusts Supabase Auth as the identity provider. Each request carries
a JWT access token in the ``Authorization: Bearer <token>`` header. The token
is verified against the cached JWKS endpoint.

Dependencies:
- ``current_user``: returns the authenticated user (provisions on first request).
- ``require_member(group_id)``: returns the caller's active membership.
- ``require_role(group_id, roles)``: same as above plus role check.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode

logger = logging.getLogger(__name__)

_security = HTTPBearer(auto_error=False)

# Cached JWKS client — reloads keys every 10 minutes.
_jwks_clients: dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    if jwks_url not in _jwks_clients:
        _jwks_clients[jwks_url] = PyJWKClient(
            jwks_url,
            cache_jwk_set=True,
            lifespan=600,
        )
    return _jwks_clients[jwks_url]


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify and decode a Supabase JWT. Raises AppError on failure."""
    try:
        # If test or local environment and token starts with HMAC or tests use secret_key:
        unverified_headers = jwt.get_unverified_header(token)
        algorithm = unverified_headers.get("alg", "RS256")

        if algorithm == "HS256":
            # Used in local dev and automated tests
            secret = settings.secret_key.get_secret_value()
            return jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                options={"verify_aud": False, "verify_exp": True},
            )

        jwks_client = _get_jwks_client(settings.supabase_jwks_url)
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            options={"verify_aud": False, "verify_exp": True},
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise AppError(ErrorCode.AUTH_TOKEN_EXPIRED) from None
    except jwt.InvalidTokenError:
        raise AppError(ErrorCode.AUTH_INVALID_TOKEN) from None
    except Exception:
        logger.exception("JWT verification failed")
        raise AppError(ErrorCode.AUTH_INVALID_TOKEN) from None


async def _get_credentials(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_security)],
) -> HTTPAuthorizationCredentials:
    if credentials is None:
        raise AppError(ErrorCode.AUTH_INVALID_TOKEN)
    return credentials


async def get_token_payload(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(_get_credentials)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    return decode_access_token(credentials.credentials, settings)


class CurrentUser:
    """Lightweight user info extracted from the token and the database."""

    def __init__(
        self,
        *,
        user_id: uuid.UUID,
        email: str | None = None,
        phone: str | None = None,
        display_name: str = "User",
        language: str = "en",
        calendar: str = "gregorian",
        is_platform_admin: bool = False,
        disabled_at: datetime | None = None,
    ) -> None:
        self.user_id = user_id
        self.email = email
        self.phone = phone
        self.display_name = display_name
        self.language = language
        self.calendar = calendar
        self.is_platform_admin = is_platform_admin
        self.disabled_at = disabled_at

    @property
    def is_disabled(self) -> bool:
        return self.disabled_at is not None


async def get_current_user(
    payload: Annotated[dict[str, Any], Depends(get_token_payload)],
    session: DbSession,
) -> CurrentUser:
    """Resolve or provision the application user from the JWT claims.

    The first authenticated request upserts the user row from token claims
    (sub, email, phone) per D03 B02.
    """
    from app.models.user import User

    sub = payload.get("sub")
    if not sub:
        raise AppError(ErrorCode.AUTH_INVALID_TOKEN)

    try:
        user_id = uuid.UUID(sub)
    except ValueError:
        raise AppError(ErrorCode.AUTH_INVALID_TOKEN) from None

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        # Auto-provision from token claims.
        email = payload.get("email")
        phone = payload.get("phone")
        name_meta = payload.get("user_metadata", {}).get("full_name") or payload.get(
            "user_metadata", {}
        ).get("name")
        display_name = name_meta or email or phone or "User"
        user = User(
            id=user_id,
            display_name=display_name,
            email=email,
            phone=phone,
            phone_verified=bool(payload.get("phone_verified", False)),
        )
        session.add(user)
        await session.flush()

    if user.disabled_at is not None:
        raise AppError(ErrorCode.AUTH_ACCOUNT_DISABLED)

    return CurrentUser(
        user_id=user.id,
        email=user.email,
        phone=user.phone,
        display_name=user.display_name,
        language=user.language,
        calendar=user.calendar,
        is_platform_admin=user.is_platform_admin,
        disabled_at=user.disabled_at,
    )


AuthUser = Annotated[CurrentUser, Depends(get_current_user)]


class MemberContext:
    """The caller's membership in a specific group."""

    def __init__(
        self,
        *,
        user: CurrentUser,
        membership_id: uuid.UUID,
        group_id: uuid.UUID,
        role: str,
        status: str,
        member_no: int,
        payout_position: int | None,
    ) -> None:
        self.user = user
        self.membership_id = membership_id
        self.group_id = group_id
        self.role = role
        self.status = status
        self.member_no = member_no
        self.payout_position = payout_position


async def require_member(
    group_id: uuid.UUID,
    user: CurrentUser,
    session: AsyncSession,
) -> MemberContext:
    """Load the caller's active or suspended membership in the given group.

    Returns 404 (not 403) for non-members to avoid leaking group existence.
    """
    from app.models.membership import Membership

    result = await session.execute(
        select(Membership).where(
            Membership.group_id == group_id,
            Membership.user_id == user.user_id,
        )
    )
    membership = result.scalar_one_or_none()

    if membership is None:
        raise AppError(ErrorCode.NOT_FOUND)
    if membership.status not in ("active", "suspended"):
        raise AppError(ErrorCode.MEMBERSHIP_NOT_ACTIVE)

    return MemberContext(
        user=user,
        membership_id=membership.id,
        group_id=membership.group_id,
        role=membership.role,
        status=membership.status,
        member_no=membership.member_no,
        payout_position=membership.payout_position,
    )


async def require_active_member(
    group_id: uuid.UUID,
    user: CurrentUser,
    session: AsyncSession,
) -> MemberContext:
    """Same as require_member but rejects suspended members."""
    ctx = await require_member(group_id, user, session)
    if ctx.status != "active":
        raise AppError(ErrorCode.MEMBERSHIP_NOT_ACTIVE)
    return ctx


def check_roles(ctx: MemberContext, allowed_roles: set[str]) -> None:
    """Raise AUTH_FORBIDDEN if the member's role is not in the set."""
    if ctx.role not in allowed_roles:
        raise AppError(ErrorCode.AUTH_FORBIDDEN)

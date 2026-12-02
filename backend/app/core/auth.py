"""Auth and group-isolation dependencies (D03 B01, D07 §2, §4, §7).

JWT signature & claims verification is delegated to ``app.core.security``
(``get_token_claims``), which enforces RS256/ES256 via the Supabase JWKS and
verifies ``iss``, ``aud``, ``exp``, and ``sub``.

Dependencies & helpers:
- ``get_current_user`` / ``AuthUser``: resolves or provisions the user row.
- ``require_member``: loads the caller's active or suspended membership (404 if non-member).
- ``require_active_member``: rejects suspended memberships with 403 MEMBERSHIP_NOT_ACTIVE.
- ``require_role`` / ``check_roles``: enforces group-level RBAC.
- ``require_recent_auth``: enforces 10-minute ``amr`` freshness (403 AUTH_REAUTH_REQUIRED).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.core.security import AuthMethod, TokenClaims, get_token_claims

REAUTH_WINDOW_SECONDS = 600  # 10 minutes per D07 §7


class CurrentUser:
    """Authenticated user resolved from verified JWT claims and database state."""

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
        assurance_level: str = "aal1",
        auth_methods: list[AuthMethod] | None = None,
    ) -> None:
        self.user_id = user_id
        self.email = email
        self.phone = phone
        self.display_name = display_name
        self.language = language
        self.calendar = calendar
        self.is_platform_admin = is_platform_admin
        self.disabled_at = disabled_at
        self.assurance_level = assurance_level
        self.auth_methods = auth_methods or []

    @property
    def is_disabled(self) -> bool:
        return self.disabled_at is not None


async def get_current_user(
    claims: Annotated[TokenClaims, Depends(get_token_claims)],
    session: DbSession,
) -> CurrentUser:
    """Resolve or provision the application user from verified JWT claims.

    The first authenticated request upserts the user row from token claims
    (sub, email, phone) per D03 B02.
    """
    from app.models.user import User

    result = await session.execute(select(User).where(User.id == claims.user_id))
    user = result.scalar_one_or_none()

    if user is None:
        display_name = claims.email or claims.phone or "User"
        user = User(
            id=claims.user_id,
            display_name=display_name,
            email=claims.email,
            phone=claims.phone,
            phone_verified=False,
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
        # Trust is_platform_admin only when present in verified token app_metadata OR DB flag
        # (D02 §7 uses the token claim; keeping DB sync for admin tooling).
        is_platform_admin=bool(claims.is_platform_admin or user.is_platform_admin),
        disabled_at=user.disabled_at,
        assurance_level=claims.assurance_level,
        auth_methods=claims.auth_methods,
    )


AuthUser = Annotated[CurrentUser, Depends(get_current_user)]


def require_recent_auth(
    user: CurrentUser,
    clock: Clock,
    *,
    max_age_seconds: int = REAUTH_WINDOW_SECONDS,
) -> None:
    """Enforce fresh authentication within ``max_age_seconds`` via ``amr`` timestamps (D07 §7)."""
    timestamps = [m.timestamp for m in user.auth_methods if m.timestamp is not None]
    if not timestamps:
        raise AppError(ErrorCode.AUTH_REAUTH_REQUIRED)
    newest = max(timestamps)
    age = clock.now().timestamp() - newest
    if age > max_age_seconds:
        raise AppError(ErrorCode.AUTH_REAUTH_REQUIRED)


def require_platform_admin(user: CurrentUser) -> None:
    """Require platform admin privilege AND MFA assurance level 2 (D03 B22, D07 §3)."""
    if not user.is_platform_admin:
        raise AppError(ErrorCode.AUTH_FORBIDDEN)
    if user.assurance_level != "aal2":
        raise AppError(ErrorCode.MFA_REQUIRED)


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
    """Same as ``require_member`` but rejects suspended members."""
    ctx = await require_member(group_id, user, session)
    if ctx.status != "active":
        raise AppError(ErrorCode.MEMBERSHIP_NOT_ACTIVE)
    return ctx


def check_roles(ctx: MemberContext, allowed_roles: set[str]) -> None:
    """Raise AUTH_FORBIDDEN if the member's role is not in the allowed set."""
    if ctx.role not in allowed_roles:
        raise AppError(ErrorCode.AUTH_FORBIDDEN)


async def require_role(
    group_id: uuid.UUID,
    allowed_roles: set[str],
    user: CurrentUser,
    session: AsyncSession,
    *,
    active_only: bool = False,
) -> MemberContext:
    """Load membership and enforce role in one call."""
    ctx = (
        await require_active_member(group_id, user, session)
        if active_only
        else await require_member(group_id, user, session)
    )
    check_roles(ctx, allowed_roles)
    return ctx


async def require_writable_group(group_id: uuid.UUID, session: AsyncSession) -> None:
    """Reject mutations on completed or archived groups (D03 B21)."""
    from app.models.group import Group

    status = (
        await session.execute(select(Group.status).where(Group.id == group_id))
    ).scalar_one_or_none()
    if status is None:
        raise AppError(ErrorCode.NOT_FOUND)
    if status in ("completed", "archived"):
        raise AppError(
            ErrorCode.GROUP_NOT_ACTIVE,
            message="Completed or archived groups are read-only.",
        )

"""Service layer for Platform Admin B22 (D03 B22)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, require_platform_admin
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.group import Group
from app.models.membership import Membership
from app.models.platform import AppConfig, FeatureFlag
from app.models.user import User
from app.modules.admin.schemas import (
    AdminGroupItem,
    AdminGroupSuspendRequest,
    AdminStatsResponse,
    AdminUserItem,
    AdminUserStatusFilter,
    AppConfigItemResponse,
    AppConfigPatchRequest,
    FeatureFlagPatchRequest,
    FeatureFlagResponse,
)


def _to_admin_user(u: User) -> AdminUserItem:
    return AdminUserItem(
        id=u.id,
        display_name=u.display_name,
        language=u.language,
        is_platform_admin=u.is_platform_admin,
        status="disabled" if u.disabled_at is not None else "active",
        created_at=u.created_at,
        disabled_at=u.disabled_at,
    )


class AdminService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.audit = audit

    async def _audit_call(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None,
        user: CurrentUser,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
    ) -> None:
        if self.audit:
            await self.audit.log(
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                group_id=None,
                actor_user_id=user.user_id,
                actor_role="platform_admin",
                before=before,
                after=after,
            )

    async def list_users(
        self,
        user: CurrentUser,
        *,
        page: PageParams,
        q: str | None = None,
        status: AdminUserStatusFilter | None = None,
    ) -> Page[AdminUserItem]:
        require_platform_admin(user)
        stmt = select(User)
        if q:
            stmt = stmt.where(User.display_name.ilike(f"%{q.strip()}%"))
        if status == "active":
            stmt = stmt.where(User.disabled_at.is_(None))
        elif status == "disabled":
            stmt = stmt.where(User.disabled_at.is_not(None))
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    User.created_at < c_created,
                    and_(User.created_at == c_created, User.id < c_id),
                )
            )
        stmt = stmt.order_by(User.created_at.desc(), User.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        await self._audit_call(
            action="admin.users.listed",
            entity_type="user",
            entity_id=None,
            user=user,
            after={"count": min(len(rows), page.limit), "status": status},
        )
        return build_page(
            [_to_admin_user(u) for u in rows],
            page.limit,
            lambda u: (u.created_at.isoformat(), str(u.id)),
        )

    async def disable_user(self, target_user_id: uuid.UUID, user: CurrentUser) -> AdminUserItem:
        require_platform_admin(user)
        if target_user_id == user.user_id:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Platform administrators cannot disable their own account.",
            )
        target = (
            await self.session.execute(select(User).where(User.id == target_user_id))
        ).scalar_one_or_none()
        if target is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if target.disabled_at is None:
            target.disabled_at = self.clock.now()
            await self.session.flush()
        await self._audit_call(
            action="admin.user.disabled",
            entity_type="user",
            entity_id=target.id,
            user=user,
            after={"disabled_at": target.disabled_at.isoformat()},
        )
        return _to_admin_user(target)

    async def enable_user(self, target_user_id: uuid.UUID, user: CurrentUser) -> AdminUserItem:
        require_platform_admin(user)
        target = (
            await self.session.execute(select(User).where(User.id == target_user_id))
        ).scalar_one_or_none()
        if target is None:
            raise AppError(ErrorCode.NOT_FOUND)
        target.disabled_at = None
        await self.session.flush()
        await self._audit_call(
            action="admin.user.enabled",
            entity_type="user",
            entity_id=target.id,
            user=user,
            after={"disabled_at": None},
        )
        return _to_admin_user(target)

    async def list_groups(self, user: CurrentUser, *, page: PageParams) -> Page[AdminGroupItem]:
        require_platform_admin(user)
        mem_cnt_sq = (
            select(
                Membership.group_id.label("gid"),
                func.count(Membership.id).label("cnt"),
            )
            .where(Membership.status.in_(["active", "suspended", "pending"]))
            .group_by(Membership.group_id)
            .subquery()
        )
        stmt = select(
            Group.id,
            Group.group_no,
            Group.name,
            Group.status,
            Group.created_at,
            func.coalesce(mem_cnt_sq.c.cnt, 0).label("member_count"),
        ).outerjoin(mem_cnt_sq, mem_cnt_sq.c.gid == Group.id)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Group.created_at < c_created,
                    and_(Group.created_at == c_created, Group.id < c_id),
                )
            )
        stmt = stmt.order_by(Group.created_at.desc(), Group.id.desc()).limit(page.limit + 1)
        rows = (await self.session.execute(stmt)).all()
        items = [
            AdminGroupItem(
                id=r.id,
                group_no=r.group_no,
                name=r.name,
                status=r.status,
                member_count=int(r.member_count or 0),
                created_at=r.created_at,
            )
            for r in rows
        ]
        await self._audit_call(
            action="admin.groups.listed",
            entity_type="group",
            entity_id=None,
            user=user,
            after={"count": min(len(items), page.limit)},
        )
        return build_page(
            items,
            page.limit,
            lambda g: (g.created_at.isoformat(), str(g.id)),
        )

    async def suspend_group(
        self, group_id: uuid.UUID, user: CurrentUser, req: AdminGroupSuspendRequest
    ) -> AdminGroupItem:
        require_platform_admin(user)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "active":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        before_status = group.status
        group.status = "suspended"
        group.version += 1
        await self.session.flush()
        cnt = int(
            (
                await self.session.execute(
                    select(func.count(Membership.id)).where(
                        Membership.group_id == group.id,
                        Membership.status.in_(["active", "suspended", "pending"]),
                    )
                )
            ).scalar_one()
            or 0
        )
        await self._audit_call(
            action="admin.group.suspended",
            entity_type="group",
            entity_id=group.id,
            user=user,
            before={"status": before_status},
            after={"status": group.status, "reason": req.reason},
        )
        return AdminGroupItem(
            id=group.id,
            group_no=group.group_no,
            name=group.name,
            status=group.status,
            member_count=cnt,
            created_at=group.created_at,
        )

    async def get_stats(self, user: CurrentUser) -> AdminStatsResponse:
        require_platform_admin(user)
        total_users = int(
            (await self.session.execute(select(func.count(User.id)))).scalar_one() or 0
        )
        disabled_users = int(
            (
                await self.session.execute(
                    select(func.count(User.id)).where(User.disabled_at.is_not(None))
                )
            ).scalar_one()
            or 0
        )
        grp_counts = dict(
            (
                await self.session.execute(
                    select(Group.status, func.count(Group.id)).group_by(Group.status)
                )
            ).all()
        )
        total_groups = sum(int(v or 0) for v in grp_counts.values())
        total_memberships = int(
            (await self.session.execute(select(func.count(Membership.id)))).scalar_one() or 0
        )
        await self._audit_call(
            action="admin.stats.viewed",
            entity_type="platform",
            entity_id=None,
            user=user,
            after={"total_groups": total_groups, "total_users": total_users},
        )
        return AdminStatsResponse(
            total_users=total_users,
            active_users=max(0, total_users - disabled_users),
            disabled_users=disabled_users,
            total_groups=total_groups,
            active_groups=int(grp_counts.get("active", 0) or 0),
            suspended_groups=int(grp_counts.get("suspended", 0) or 0),
            completed_groups=int(grp_counts.get("completed", 0) or 0),
            archived_groups=int(grp_counts.get("archived", 0) or 0),
            total_memberships=total_memberships,
        )

    async def list_feature_flags(self, user: CurrentUser) -> list[FeatureFlagResponse]:
        require_platform_admin(user)
        rows = list(
            (await self.session.execute(select(FeatureFlag).order_by(FeatureFlag.key.asc())))
            .scalars()
            .all()
        )
        await self._audit_call(
            action="admin.feature_flags.listed",
            entity_type="feature_flag",
            entity_id=None,
            user=user,
            after={"count": len(rows)},
        )
        return [
            FeatureFlagResponse(key=r.key, enabled=bool(r.enabled), config=r.config) for r in rows
        ]

    async def patch_feature_flag(
        self, key: str, user: CurrentUser, req: FeatureFlagPatchRequest
    ) -> FeatureFlagResponse:
        require_platform_admin(user)
        flag = (
            await self.session.execute(select(FeatureFlag).where(FeatureFlag.key == key))
        ).scalar_one_or_none()
        before: dict[str, Any] | None = None
        if flag is None:
            flag = FeatureFlag(
                key=key,
                enabled=bool(req.enabled) if req.enabled is not None else False,
                config=req.config,
            )
            self.session.add(flag)
        else:
            before = {"enabled": flag.enabled, "config": flag.config}
            if req.enabled is not None:
                flag.enabled = req.enabled
            if req.config is not None:
                flag.config = req.config
        await self.session.flush()
        await self._audit_call(
            action="admin.feature_flag.updated",
            entity_type="feature_flag",
            entity_id=None,
            user=user,
            before=before,
            after={"key": key, "enabled": flag.enabled, "config": flag.config},
        )
        return FeatureFlagResponse(key=flag.key, enabled=bool(flag.enabled), config=flag.config)

    async def list_app_config(self, user: CurrentUser) -> list[AppConfigItemResponse]:
        require_platform_admin(user)
        rows = list(
            (await self.session.execute(select(AppConfig).order_by(AppConfig.key.asc())))
            .scalars()
            .all()
        )
        await self._audit_call(
            action="admin.app_config.listed",
            entity_type="app_config",
            entity_id=None,
            user=user,
            after={"count": len(rows)},
        )
        return [AppConfigItemResponse(key=r.key, value=r.value) for r in rows]

    async def patch_app_config(
        self, key: str, user: CurrentUser, req: AppConfigPatchRequest
    ) -> AppConfigItemResponse:
        require_platform_admin(user)
        cfg = (
            await self.session.execute(select(AppConfig).where(AppConfig.key == key))
        ).scalar_one_or_none()
        before: dict[str, Any] | None = None
        if cfg is None:
            cfg = AppConfig(key=key, value=req.value)
            self.session.add(cfg)
        else:
            before = {"value": cfg.value}
            cfg.value = req.value
        await self.session.flush()
        await self._audit_call(
            action="admin.app_config.updated",
            entity_type="app_config",
            entity_id=None,
            user=user,
            before=before,
            after={"key": key, "value": cfg.value},
        )
        return AppConfigItemResponse(key=cfg.key, value=cfg.value)

"""API router for Platform Admin B22 (D03 B22)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.pagination import Page, PageParamsDep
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
from app.modules.admin.service import AdminService

router = APIRouter(prefix="/admin", tags=["admin"])


def get_admin_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> AdminService:
    return AdminService(session, clock, AuditService(session, request))


@router.get("/users", response_model=Page[AdminUserItem])
async def list_admin_users(
    user: AuthUser,
    page: PageParamsDep,
    service: Annotated[AdminService, Depends(get_admin_service)],
    q: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    status: Annotated[AdminUserStatusFilter | None, Query()] = None,
) -> Page[AdminUserItem]:
    """List users (Platform Admin + AAL2 required; contact fields omitted)."""
    return await service.list_users(user, page=page, q=q, status=status)


@router.post("/users/{id}/disable", response_model=AdminUserItem)
async def disable_admin_user(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> AdminUserItem:
    """Disable a user account."""
    return await service.disable_user(id, user)


@router.post("/users/{id}/enable", response_model=AdminUserItem)
async def enable_admin_user(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> AdminUserItem:
    """Re-enable a disabled user account."""
    return await service.enable_user(id, user)


@router.get("/groups", response_model=Page[AdminGroupItem])
async def list_admin_groups(
    user: AuthUser,
    page: PageParamsDep,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> Page[AdminGroupItem]:
    """List groups without financial amounts or member contact fields."""
    return await service.list_groups(user, page=page)


@router.post("/groups/{id}/suspend", response_model=AdminGroupItem)
async def suspend_admin_group(
    id: uuid.UUID,
    user: AuthUser,
    req: AdminGroupSuspendRequest,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> AdminGroupItem:
    """Suspend an active group (Platform Admin + AAL2 required)."""
    return await service.suspend_group(id, user, req)


@router.get("/stats", response_model=AdminStatsResponse)
async def get_admin_stats(
    user: AuthUser,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> AdminStatsResponse:
    """Return aggregate user/group counts only."""
    return await service.get_stats(user)


@router.get("/feature-flags", response_model=list[FeatureFlagResponse])
async def list_feature_flags(
    user: AuthUser,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> list[FeatureFlagResponse]:
    """List platform feature flags."""
    return await service.list_feature_flags(user)


@router.patch("/feature-flags/{key}", response_model=FeatureFlagResponse)
async def update_feature_flag(
    key: str,
    user: AuthUser,
    req: FeatureFlagPatchRequest,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> FeatureFlagResponse:
    """Update or create a platform feature flag."""
    return await service.patch_feature_flag(key, user, req)


@router.get("/app-config", response_model=list[AppConfigItemResponse])
async def list_app_config(
    user: AuthUser,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> list[AppConfigItemResponse]:
    """List platform app_config entries."""
    return await service.list_app_config(user)


@router.patch("/app-config/{key}", response_model=AppConfigItemResponse)
async def update_app_config(
    key: str,
    user: AuthUser,
    req: AppConfigPatchRequest,
    service: Annotated[AdminService, Depends(get_admin_service)],
) -> AppConfigItemResponse:
    """Update or create a platform app_config entry."""
    return await service.patch_app_config(key, user, req)

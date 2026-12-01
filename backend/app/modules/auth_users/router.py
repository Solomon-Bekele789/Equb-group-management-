"""API router for Auth and Users module B02 (D03 B02)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.database import DbSession
from app.modules.auth_users.schemas import (
    DeviceRegisterRequest,
    DeviceResponse,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdateRequest,
    UserExportData,
    UserGroupMembershipResponse,
    UserResponse,
    UserUpdateRequest,
)
from app.modules.auth_users.service import UserService

router = APIRouter(prefix="/me", tags=["users"])


def get_user_service(session: DbSession, request: Request) -> UserService:
    audit = AuditService(session, request)
    return UserService(session, audit)


@router.get("", response_model=UserResponse)
async def get_me(
    user: AuthUser,
    service: Annotated[UserService, Depends(get_user_service)],
) -> UserResponse:
    """Get the current user's profile."""
    return await service.get_me(user)


@router.patch("", response_model=UserResponse)
async def update_me(
    user: AuthUser,
    req: UserUpdateRequest,
    service: Annotated[UserService, Depends(get_user_service)],
) -> UserResponse:
    """Update profile details."""
    return await service.update_me(user, req)


@router.get("/groups", response_model=list[UserGroupMembershipResponse])
async def get_my_groups(
    user: AuthUser,
    service: Annotated[UserService, Depends(get_user_service)],
) -> list[UserGroupMembershipResponse]:
    """List groups the caller belongs to."""
    return await service.get_my_groups(user)


@router.post("/devices", response_model=DeviceResponse)
async def register_device(
    user: AuthUser,
    req: DeviceRegisterRequest,
    service: Annotated[UserService, Depends(get_user_service)],
) -> DeviceResponse:
    """Register or reassign a device token."""
    return await service.register_device(user, req)


@router.delete("/devices/{token}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_device(
    token: str,
    user: AuthUser,
    service: Annotated[UserService, Depends(get_user_service)],
) -> Response:
    """Revoke a device token."""
    await service.revoke_device(user, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notification-preferences", response_model=NotificationPreferencesResponse)
async def get_notification_preferences(
    user: AuthUser,
    service: Annotated[UserService, Depends(get_user_service)],
) -> NotificationPreferencesResponse:
    """Get per-category notification preferences."""
    return await service.get_notification_preferences(user)


@router.patch("/notification-preferences", response_model=NotificationPreferencesResponse)
async def update_notification_preferences(
    user: AuthUser,
    req: NotificationPreferencesUpdateRequest,
    service: Annotated[UserService, Depends(get_user_service)],
) -> NotificationPreferencesResponse:
    """Update notification preferences."""
    return await service.update_notification_preferences(user, req)


@router.get("/export", response_model=UserExportData)
async def export_data(
    user: AuthUser,
    service: Annotated[UserService, Depends(get_user_service)],
) -> UserExportData:
    """Export all caller's own data (GDPR / privacy compliance)."""
    return await service.export_user_data(user)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    user: AuthUser,
    service: Annotated[UserService, Depends(get_user_service)],
) -> Response:
    """Delete and anonymize account."""
    await service.delete_account(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

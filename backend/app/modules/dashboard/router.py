"""API router for Dashboard module B18 (D03 B18)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import AuthUser, require_member
from app.core.database import DbSession
from app.modules.dashboard.schemas import (
    MemberDashboardResponse,
    OfficerDashboardResponse,
    UserOverviewResponse,
)
from app.modules.dashboard.service import DashboardService

router = APIRouter(tags=["dashboard"])


def get_dashboard_service(session: DbSession) -> DashboardService:
    return DashboardService(session)


@router.get(
    "/groups/{id}/dashboard",
    response_model=OfficerDashboardResponse | MemberDashboardResponse,
)
async def get_group_dashboard(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
    session: DbSession,
) -> OfficerDashboardResponse | MemberDashboardResponse:
    """Get group dashboard summary (shape tailored to officer vs member)."""
    membership = await require_member(
        group_id=id,
        user=user,
        session=session,
        allowed_roles=["owner", "treasurer", "secretary", "member", "auditor"],
    )
    return await service.get_group_dashboard(id, membership)


@router.get("/me/overview", response_model=UserOverviewResponse)
async def get_user_overview(
    user: AuthUser,
    service: Annotated[DashboardService, Depends(get_dashboard_service)],
) -> UserOverviewResponse:
    """Get caller's overview across all active/pending groups."""
    return await service.get_user_overview(user)

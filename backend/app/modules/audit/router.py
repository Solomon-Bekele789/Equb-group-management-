"""API router for Audit Logs module B19 (D03 B19, D06 §11)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.auth import AuthUser, check_roles, require_member
from app.core.database import DbSession
from app.modules.audit.schemas import AuditLogPage, AuditLogResponse
from app.modules.audit.service import AuditReadService

router = APIRouter(tags=["audit"])


def get_audit_read_service(session: DbSession) -> AuditReadService:
    return AuditReadService(session)


@router.get("/groups/{id}/audit-logs", response_model=AuditLogPage)
async def list_group_audit_logs(
    id: uuid.UUID,
    user: AuthUser,
    service: Annotated[AuditReadService, Depends(get_audit_read_service)],
    session: DbSession,
    actor_id: uuid.UUID | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    cursor: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
) -> AuditLogPage:
    """List group audit logs (Owner and Auditor only)."""
    ctx = await require_member(id, user, session)
    check_roles(ctx, {"owner", "auditor"})
    return await service.list_audit_logs(
        group_id=id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        from_date=from_date,
        to_date=to_date,
        cursor=cursor,
        limit=limit,
    )


@router.get("/audit-logs/{id}", response_model=AuditLogResponse)
async def get_audit_log(
    id: int,
    user: AuthUser,
    service: Annotated[AuditReadService, Depends(get_audit_read_service)],
    session: DbSession,
) -> AuditLogResponse:
    """Get single audit log entry (Owner and Auditor for group logs; admin or own for user logs)."""
    log = await service.get_audit_log(id)
    if log.group_id is not None:
        ctx = await require_member(log.group_id, user, session)
        check_roles(ctx, {"owner", "auditor"})
    elif not user.is_platform_admin and log.actor_user_id != user.user_id:
        from app.core.errors import AppError, ErrorCode

        raise AppError(ErrorCode.NOT_FOUND)
    return log

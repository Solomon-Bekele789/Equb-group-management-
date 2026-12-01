"""Service for Audit Logs module B19 (D03 B19, D06 §11)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.pagination import clamp_page_size, decode_cursor, encode_cursor
from app.models.audit import AuditLog
from app.modules.audit.schemas import AuditLogPage, AuditLogResponse


class AuditReadService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _to_response(self, log: AuditLog) -> AuditLogResponse:
        return AuditLogResponse(
            id=log.id,
            group_id=log.group_id,
            actor_user_id=log.actor_user_id,
            actor_role=log.actor_role,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            before=log.before,
            after=log.after,
            ip=log.ip,
            user_agent=log.user_agent,
            request_id=log.request_id,
            created_at=log.created_at,
        )

    async def list_audit_logs(
        self,
        group_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        action: str | None = None,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> AuditLogPage:
        page_size = clamp_page_size(limit)
        query = select(AuditLog).where(AuditLog.group_id == group_id)

        if actor_id:
            query = query.where(AuditLog.actor_user_id == actor_id)
        if action:
            query = query.where(AuditLog.action == action)
        if entity_type:
            query = query.where(AuditLog.entity_type == entity_type)
        if entity_id:
            query = query.where(AuditLog.entity_id == entity_id)
        if from_date:
            query = query.where(AuditLog.created_at >= from_date)
        if to_date:
            query = query.where(AuditLog.created_at <= to_date)

        if cursor:
            decoded = decode_cursor(cursor, expected_length=1)
            cursor_id = decoded[0]
            if isinstance(cursor_id, int):
                query = query.where(AuditLog.id < cursor_id)

        query = query.order_by(AuditLog.id.desc()).limit(page_size + 1)
        result = await self.session.execute(query)
        logs = result.scalars().all()

        has_more = len(logs) > page_size
        items = logs[:page_size]
        next_cursor = None
        if has_more and items:
            next_cursor = encode_cursor([items[-1].id])

        return AuditLogPage(
            items=[self._to_response(item) for item in items],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_audit_log(self, log_id: int) -> AuditLogResponse:
        res = await self.session.execute(select(AuditLog).where(AuditLog.id == log_id))
        log = res.scalar_one_or_none()
        if log is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return self._to_response(log)

"""Audit service (D03 B01, D06 §11).

Every state-changing service call writes an audit record in the same
transaction. The audit log is append-only.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.request_id import request_id_var


class AuditService:
    """Writes audit log entries within the active transaction."""

    def __init__(self, session: AsyncSession, request: Request | None = None) -> None:
        self._session = session
        self._request = request

    async def log(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None = None,
        group_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
        actor_role: str | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
    ) -> None:
        from app.models.audit import AuditLog

        ip = None
        user_agent = None
        if self._request is not None:
            client = self._request.client
            ip = client.host if client else None
            user_agent = self._request.headers.get("user-agent")

        entry = AuditLog(
            group_id=group_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
            ip=ip,
            user_agent=user_agent,
            request_id=request_id_var.get(),
        )
        self._session.add(entry)

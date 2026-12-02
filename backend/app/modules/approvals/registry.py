"""Executor protocol and registry for multi-signature approvals B11."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.clock import Clock
from app.models.approval import ApprovalRequest


class ApprovalHandler(Protocol):
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None: ...

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]: ...


_REGISTRY: dict[str, ApprovalHandler] = {}


def register_handler(action: str, handler: ApprovalHandler) -> None:
    """Register a validation & execution handler for an approval action."""
    _REGISTRY[action] = handler


def get_handler(action: str) -> ApprovalHandler | None:
    """Return the registered handler for ``action``, if any."""
    return _REGISTRY.get(action)


def clear_registry() -> None:
    _REGISTRY.clear()

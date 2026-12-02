"""Audit service (D03 B01, D06 §11, D07 §9).

Every state-changing service call writes an audit record in the same
transaction. Sensitive fields (tokens, passwords, invitation codes, full phone
numbers, payment references) are redacted before persistence.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.request_id import request_id_var

_REDACTED = "[REDACTED]"
_SECRET_KEYS = {
    "token",
    "access_token",
    "refresh_token",
    "password",
    "secret",
    "secret_key",
    "code",
    "invitation_code",
    "reference",
    "payment_reference",
}


def _mask_phone(value: str) -> str:
    stripped = value.strip()
    if len(stripped) <= 6:
        return "***"
    return f"{stripped[:4]}***{stripped[-2:]}"


def redact_audit_payload(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a deep copy of ``payload`` with sensitive fields masked/redacted."""
    if payload is None:
        return None
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        lowered = key.lower()
        if lowered in _SECRET_KEYS or lowered.endswith("_token") or lowered.endswith("_secret"):
            cleaned[key] = _REDACTED if value is not None else None
        elif (lowered == "phone" or lowered.endswith("_phone")) and isinstance(value, str):
            cleaned[key] = _mask_phone(value)
        elif isinstance(value, dict):
            cleaned[key] = redact_audit_payload(value)
        elif isinstance(value, list):
            cleaned[key] = [
                redact_audit_payload(item) if isinstance(item, dict) else item for item in value
            ]
        else:
            cleaned[key] = value
    return cleaned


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
            before=redact_audit_payload(before),
            after=redact_audit_payload(after),
            ip=ip,
            user_agent=user_agent,
            request_id=request_id_var.get(),
        )
        self._session.add(entry)

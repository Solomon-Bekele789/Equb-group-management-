"""Idempotency key support (D03 B01, D06 §3).

Mutations marked [idem] require the ``Idempotency-Key`` header. A repeated key
with the same body replays the stored response; with a different body it
returns 409 IDEMPOTENCY_CONFLICT.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthUser
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode

IDEMPOTENCY_HEADER = "Idempotency-Key"
IDEMPOTENCY_TTL = timedelta(hours=48)


def _hash_body(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


async def check_idempotency(
    *,
    user_id: uuid.UUID,
    key: str,
    request: Request,
    session: AsyncSession,
) -> dict[str, Any] | None:
    """Check if this idempotency key was already used.

    Returns the stored response if found with matching body hash.
    Raises IDEMPOTENCY_CONFLICT if the body differs.
    Returns None for a new key.
    """
    from app.models.idempotency import IdempotencyKey

    body = await request.body()
    request_hash = _hash_body(body)

    result = await session.execute(
        select(IdempotencyKey)
        .where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
        .with_for_update()
    )
    existing = result.scalar_one_or_none()

    now = datetime.now(UTC)
    if existing is not None:
        if existing.expires_at is not None and existing.expires_at <= now:
            # Expired key: reset and allow reuse
            existing.method = request.method
            existing.path = str(request.url.path)
            existing.request_hash = request_hash
            existing.response_status = None
            existing.response_body = None
            existing.created_at = now
            existing.expires_at = now + IDEMPOTENCY_TTL
            await session.flush()
            return None
        if existing.request_hash != request_hash or existing.path != str(request.url.path):
            raise AppError(ErrorCode.IDEMPOTENCY_CONFLICT)
        if existing.response_body is not None:
            return {
                "status_code": existing.response_status or 200,
                "body": existing.response_body,
            }
        # In-flight duplicate request on the same key
        raise AppError(ErrorCode.CONFLICT)

    entry = IdempotencyKey(
        user_id=user_id,
        key=key,
        method=request.method,
        path=str(request.url.path),
        request_hash=request_hash,
        created_at=now,
        expires_at=now + IDEMPOTENCY_TTL,
    )
    session.add(entry)
    await session.flush()
    return None


async def store_idempotency_response(
    *,
    user_id: uuid.UUID,
    key: str,
    status_code: int,
    body: dict[str, Any],
    session: AsyncSession,
) -> None:
    """Store the response for replay on subsequent calls with the same key."""
    from app.models.idempotency import IdempotencyKey

    result = await session.execute(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
    )
    entry = result.scalar_one_or_none()
    if entry is not None:
        entry.response_status = status_code
        entry.response_body = body


class IdempotencyGuard:
    """Per-request idempotency helper injected into [idem] endpoints."""

    def __init__(
        self,
        *,
        user_id: uuid.UUID,
        key: str,
        session: AsyncSession,
        replay: dict[str, Any] | None,
    ) -> None:
        self.user_id = user_id
        self.key = key
        self.session = session
        self.replay = replay

    @property
    def replay_response(self) -> JSONResponse | None:
        if self.replay is None:
            return None
        return JSONResponse(
            status_code=int(self.replay["status_code"]),
            content=self.replay["body"],
        )

    async def save(self, payload: BaseModel | dict[str, Any], *, status_code: int = 200) -> None:
        body = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
        await store_idempotency_response(
            user_id=self.user_id,
            key=self.key,
            status_code=status_code,
            body=body,
            session=self.session,
        )


async def require_idempotency(
    request: Request,
    user: AuthUser,
    session: DbSession,
) -> IdempotencyGuard:
    """Require ``Idempotency-Key`` header and check for replay/conflict."""
    raw_key = request.headers.get(IDEMPOTENCY_HEADER, "").strip()
    if not raw_key or len(raw_key) > 128:
        raise AppError(ErrorCode.IDEMPOTENCY_KEY_REQUIRED)

    replay = await check_idempotency(
        user_id=user.user_id,
        key=raw_key,
        request=request,
        session=session,
    )
    return IdempotencyGuard(
        user_id=user.user_id,
        key=raw_key,
        session=session,
        replay=replay,
    )


IdempotencyDep = Annotated[IdempotencyGuard, Depends(require_idempotency)]

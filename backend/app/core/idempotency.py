"""Idempotency key support (D03 B01).

Mutations marked [idem] require the Idempotency-Key header. A repeated key
with the same body replays the stored response; with a different body it
returns 409 IDEMPOTENCY_CONFLICT.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
    )
    existing = result.scalar_one_or_none()

    if existing is not None:
        if existing.request_hash != request_hash:
            raise AppError(ErrorCode.IDEMPOTENCY_CONFLICT)
        # Replay the stored response.
        if existing.response_body is not None:
            return {
                "status_code": existing.response_status or 200,
                "body": existing.response_body,
            }
        # Key was stored but response not yet recorded (still in-flight).
        return None

    # New key — store it.
    now = datetime.now(UTC)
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

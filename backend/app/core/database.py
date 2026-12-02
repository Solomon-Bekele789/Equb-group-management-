"""Database engine and per-request session (D02 §9, D03 §1).

- The API talks to PostgreSQL through SQLAlchemy async with the asyncpg driver.
- ``DATABASE_URL`` points to the Supabase pooler (transaction mode, port 6543).
  In that mode asyncpg's prepared-statement cache must be switched off.
- Each request gets one session from ``get_session``. The service commits once
  at the end; anything not committed is rolled back when the session closes.
"""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base for all ORM models."""


def prepare_database_url(raw_url: str) -> tuple[URL, dict[str, Any]]:
    """Turn the URL from ``.env`` into a URL and connect arguments asyncpg accepts.

    Accepts ``postgresql://`` (adds the asyncpg driver) and removes
    ``?sslmode=...`` (asyncpg calls it ``ssl``).
    """
    url = make_url(raw_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")

    connect_args: dict[str, Any] = {
        # Supabase pooler in transaction mode cannot reuse prepared statements.
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    }

    query = dict(url.query)
    sslmode = query.pop("sslmode", None)
    if sslmode is not None:
        url = url.set(query=query)
        connect_args["ssl"] = sslmode if isinstance(sslmode, str) else sslmode[0]
    return url, connect_args


@lru_cache
def get_engine() -> AsyncEngine:
    url, connect_args = prepare_database_url(get_settings().database_url)
    return create_async_engine(
        url,
        connect_args=connect_args,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
    )


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one transaction per request, committed on success or rolled back."""
    async with get_sessionmaker()() as session:
        try:
            yield session
            if session.in_transaction():
                await session.commit()
        except Exception:
            await session.rollback()
            raise


DbSession = Annotated[AsyncSession, Depends(get_session)]


async def dispose_engine() -> None:
    """Close all pooled connections. Called when the API shuts down."""
    if get_engine.cache_info().currsize == 0:
        return
    await get_engine().dispose()
    get_sessionmaker.cache_clear()
    get_engine.cache_clear()

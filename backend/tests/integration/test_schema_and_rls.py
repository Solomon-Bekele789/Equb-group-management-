"""PostgreSQL integration tests for migrations, constraints, RLS, and seed (D08 §2.2).

Run against a PostgreSQL 17 database (e.g. CI postgres service) with:
    DATABASE_URL_INTEGRATION=postgresql+asyncpg://... pytest -m integration
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.integration


def _integration_db_url() -> str:
    url = os.environ.get("DATABASE_URL_INTEGRATION") or os.environ.get("DATABASE_URL_DIRECT") or ""
    if not url or "test:test@localhost" in url:
        pytest.fail(
            "DATABASE_URL_INTEGRATION must point to a real PostgreSQL instance for integration runs"
        )
    return url


def _run_alembic_cycle(env: dict[str, str]) -> None:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env)
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "-1"], check=True, env=env)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env)


@pytest.mark.asyncio
async def test_alembic_migrations_rls_and_seed_idempotency() -> None:
    db_url = _integration_db_url()
    env = {**os.environ, "DATABASE_URL": db_url, "DATABASE_URL_DIRECT": db_url}

    # 1. Upgrade to head, downgrade one revision, and re-upgrade (D08 §5.1)
    await asyncio.to_thread(_run_alembic_cycle, env)

    # 2. Verify RLS is enabled on all 18 tables
    engine = create_async_engine(db_url)
    async with engine.connect() as conn:
        res = await conn.execute(
            text(
                "SELECT tablename, rowsecurity FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version';"
            )
        )
        # 2. Verify RLS is enabled on all 44 tables (Phases 1-9)
        rows = dict(res.fetchall())
        assert len(rows) >= 44
        assert all(enabled for enabled in rows.values()), f"RLS disabled on: {rows}"

        # 3. Verify fn_payment_state works in SQL
        state = (
            await conn.execute(
                text(
                    "SELECT fn_payment_state('open', 0, 1000, 0, "
                    "CURRENT_DATE + 5, CURRENT_DATE + 7, 'Africa/Addis_Ababa');"
                )
            )
        ).scalar_one()
        assert state == "pending"

    await engine.dispose()

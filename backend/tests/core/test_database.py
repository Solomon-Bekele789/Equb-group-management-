from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_session, prepare_database_url
from app.main import create_app

# ---- URL preparation -----------------------------------------------------


def test_plain_postgresql_url_gets_the_asyncpg_driver() -> None:
    url, _ = prepare_database_url("postgresql://user:pass@host:6543/postgres")

    assert url.drivername == "postgresql+asyncpg"
    assert url.host == "host"
    assert url.port == 6543


def test_asyncpg_url_is_left_alone() -> None:
    url, _ = prepare_database_url("postgresql+asyncpg://user:pass@host:5432/postgres")

    assert url.drivername == "postgresql+asyncpg"


def test_prepared_statement_cache_is_disabled_for_the_pooler() -> None:
    _, connect_args = prepare_database_url("postgresql://user:pass@host:6543/postgres")

    assert connect_args["statement_cache_size"] == 0
    assert connect_args["prepared_statement_cache_size"] == 0


def test_sslmode_is_converted_to_the_asyncpg_ssl_argument() -> None:
    url, connect_args = prepare_database_url(
        "postgresql://user:pass@host:5432/postgres?sslmode=require"
    )

    assert "sslmode" not in url.query
    assert connect_args["ssl"] == "require"


# ---- /ready --------------------------------------------------------------


class _WorkingSession:
    async def execute(self, statement: Any) -> None:
        return None


class _BrokenSession:
    async def execute(self, statement: Any) -> None:
        raise ConnectionError("database password is hunter2")


def _client_with_session(session: object) -> Iterator[TestClient]:
    app = create_app()

    async def fake_session() -> AsyncIterator[object]:
        yield session

    app.dependency_overrides[get_session] = fake_session
    with TestClient(app) as client:
        yield client


@pytest.fixture
def working_client() -> Iterator[TestClient]:
    yield from _client_with_session(_WorkingSession())


@pytest.fixture
def broken_client() -> Iterator[TestClient]:
    yield from _client_with_session(_BrokenSession())


def test_ready_when_the_database_answers(working_client: TestClient) -> None:
    for path in ("/ready", "/api/v1/ready"):
        response = working_client.get(path)

        assert response.status_code == 200
        assert response.json() == {"status": "ready", "database": True}


def test_not_ready_when_the_database_fails(broken_client: TestClient) -> None:
    response = broken_client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": False}
    assert "hunter2" not in response.text

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_session
from app.main import create_app


@pytest.fixture
def test_app():
    return create_app()


def test_ready_endpoint_success(test_app) -> None:
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=None)

    async def mock_get_session():
        yield mock_session

    test_app.dependency_overrides[get_session] = mock_get_session

    with TestClient(test_app) as client:
        response = client.get("/api/v1/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "database": True}

        root_response = client.get("/ready")
        assert root_response.status_code == 200
        assert root_response.json() == {"status": "ready", "database": True}


def test_ready_endpoint_database_failure(test_app) -> None:
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=RuntimeError("DB unreachable"))

    async def mock_get_session():
        yield mock_session

    test_app.dependency_overrides[get_session] = mock_get_session

    with TestClient(test_app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "database": False}

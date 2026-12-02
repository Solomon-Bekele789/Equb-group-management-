from collections.abc import AsyncIterator, Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.database import get_session
from app.main import create_app
from tests.conftest import TEST_ENV


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()

    class _EmptySession:
        async def execute(self, _stmt: object) -> MagicMock:
            res = MagicMock()
            res.scalars.return_value.all.return_value = []
            return res

    async def _fake_session() -> AsyncIterator[object]:
        yield _EmptySession()

    app.dependency_overrides[get_session] = _fake_session
    with TestClient(app) as test_client:
        yield test_client


def test_health_is_available_at_the_root_and_under_the_api_prefix(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_root_health_is_hidden_from_the_api_docs(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "/api/v1/health" in paths
    assert "/api/v1/app-config" in paths
    assert "/health" not in paths


def test_app_config_returns_only_public_values(client: TestClient) -> None:
    response = client.get("/api/v1/app-config")

    assert response.status_code == 200
    assert response.json() == {
        "min_mobile_version": "1.0.0",
        "maintenance_message": None,
        "feature_flags": {},
    }


def test_cors_allows_the_configured_web_origin_only(client: TestClient) -> None:
    allowed = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    other = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in other.headers


# ---- settings ------------------------------------------------------------


def _settings(**overrides: str) -> Settings:
    values = {name.lower(): value for name, value in TEST_ENV.items()}
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_settings_split_allowed_origins() -> None:
    settings = _settings(allowed_origins="http://localhost:5173, https://staging.equb.app")

    assert settings.cors_origins == ["http://localhost:5173", "https://staging.equb.app"]


def test_settings_reject_a_wildcard_origin() -> None:
    with pytest.raises(ValidationError):
        _settings(allowed_origins="*")


def test_settings_reject_a_short_secret_key() -> None:
    with pytest.raises(ValidationError):
        _settings(secret_key="too-short")


def test_secrets_are_hidden_when_settings_are_printed() -> None:
    settings = _settings(supabase_service_role_key="very-secret-value")

    assert "very-secret-value" not in repr(settings)

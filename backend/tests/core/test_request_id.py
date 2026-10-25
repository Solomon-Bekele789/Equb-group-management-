import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.errors import REQUEST_ID_HEADER
from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


def test_a_new_request_id_is_generated_when_missing(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    generated = response.headers[REQUEST_ID_HEADER]
    assert str(uuid.UUID(generated)) == generated


def test_a_safe_request_id_from_the_client_is_kept(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: "web-1234.abcd_EF"})

    assert response.headers[REQUEST_ID_HEADER] == "web-1234.abcd_EF"


@pytest.mark.parametrize("unsafe", ["short", "has spaces in it!!", "x" * 65])
def test_an_unsafe_request_id_is_replaced(client: TestClient, unsafe: str) -> None:
    response = client.get("/api/v1/health", headers={REQUEST_ID_HEADER: unsafe})

    replaced = response.headers[REQUEST_ID_HEADER]
    assert replaced != unsafe
    assert str(uuid.UUID(replaced)) == replaced


def test_each_request_gets_its_own_id(client: TestClient) -> None:
    first = client.get("/api/v1/health").headers[REQUEST_ID_HEADER]
    second = client.get("/api/v1/health").headers[REQUEST_ID_HEADER]

    assert first != second

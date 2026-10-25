from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import Field

from app.core.errors import (
    REQUEST_ID_HEADER,
    AppError,
    ErrorCode,
    ErrorDetail,
    error_message_keys,
)
from app.core.schemas import ApiModel
from app.main import create_app

ERROR_BODY_KEYS = {"code", "message_key", "message", "details", "request_id"}


class _Body(ApiModel):
    name: str = Field(min_length=2)


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()

    async def raise_app_error() -> None:
        raise AppError(ErrorCode.PAYMENT_ALREADY_VERIFIED)

    async def raise_with_details() -> None:
        raise AppError(
            ErrorCode.RATE_LIMITED,
            details=[ErrorDetail(field="amount", issue_key="errors.field.tooLarge")],
            headers={"Retry-After": "30"},
        )

    async def validate(body: _Body) -> dict[str, str]:
        return {"name": body.name}

    async def boom() -> None:
        raise RuntimeError("do-not-leak-this")

    app.add_api_route("/t/app-error", raise_app_error)
    app.add_api_route("/t/with-details", raise_with_details)
    app.add_api_route("/t/validate", validate, methods=["POST"])
    app.add_api_route("/t/boom", boom)

    # raise_server_exceptions=False lets us see the 500 response a real client would get.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_domain_error_uses_the_standard_body(client: TestClient) -> None:
    response = client.get("/t/app-error")

    assert response.status_code == 409
    body = response.json()
    assert set(body) == ERROR_BODY_KEYS
    assert body["code"] == "PAYMENT_ALREADY_VERIFIED"
    assert body["message_key"] == "errors.payment.alreadyVerified"
    assert body["message"] == "This payment was already verified."
    assert body["details"] == []
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]


def test_domain_error_can_carry_details_and_headers(client: TestClient) -> None:
    response = client.get("/t/with-details")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "30"
    assert response.json()["details"] == [
        {"field": "amount", "issue_key": "errors.field.tooLarge"}
    ]


def test_validation_error_lists_fields_without_echoing_input(client: TestClient) -> None:
    response = client.post("/t/validate", json={"name": "a", "extra": "secret-value"})

    assert response.status_code == 422
    body = response.json()
    assert set(body) == ERROR_BODY_KEYS
    assert body["code"] == "VALIDATION_ERROR"
    issues = {(d["field"], d["issue_key"]) for d in body["details"]}
    assert ("name", "errors.field.stringTooShort") in issues
    assert ("extra", "errors.field.extraForbidden") in issues
    assert "secret-value" not in response.text


def test_unknown_path_returns_not_found_in_the_standard_body(client: TestClient) -> None:
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == ERROR_BODY_KEYS
    assert body["code"] == "NOT_FOUND"


def test_wrong_method_keeps_its_status_and_the_standard_body(client: TestClient) -> None:
    response = client.post("/api/v1/health")

    assert response.status_code == 405
    assert set(response.json()) == ERROR_BODY_KEYS


def test_unexpected_error_hides_details_from_the_client(client: TestClient) -> None:
    response = client.get("/t/boom")

    assert response.status_code == 500
    body = response.json()
    assert set(body) == ERROR_BODY_KEYS
    assert body["code"] == "INTERNAL_ERROR"
    assert "do-not-leak-this" not in response.text
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]


@pytest.mark.parametrize("code", list(ErrorCode))
def test_every_error_code_has_a_status_and_message_key(code: ErrorCode) -> None:
    error = AppError(code)
    assert 400 <= error.status_code <= 599
    assert error.message_key.startswith("errors.")
    assert error.message


def test_message_keys_are_unique() -> None:
    keys = error_message_keys()
    assert len(keys) == len(set(keys))

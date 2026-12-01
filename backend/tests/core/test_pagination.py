from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import AppError, ErrorCode, register_exception_handlers
from app.core.pagination import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    PageParamsDep,
    build_page,
    decode_cursor,
    encode_cursor,
)

# ---- cursor encoding -----------------------------------------------------


def test_cursor_round_trips() -> None:
    values = ["2026-10-25T10:00:00Z", "a1b2c3", 42, None]

    assert decode_cursor(encode_cursor(values), expected_length=4) == values


def test_cursor_is_url_safe() -> None:
    cursor = encode_cursor(["???>>>", "~~~"])

    assert all(ch.isalnum() or ch in "-_" for ch in cursor)


@pytest.mark.parametrize(
    "bad",
    [
        "not-base64!!",
        "",
        encode_cursor([]),  # wrong length
        encode_cursor(["a", "b"]),  # wrong length for expected_length=1
        "e30",  # {} is not a list
        "W3RydWVd",  # [true] is not an allowed value
        "W1sxXV0",  # [[1]] nested list is not an allowed value
    ],
)
def test_bad_cursors_are_rejected(bad: str) -> None:
    with pytest.raises(AppError) as error:
        decode_cursor(bad, expected_length=1)

    assert error.value.code == ErrorCode.INVALID_CURSOR
    assert error.value.status_code == 400


# ---- building a page -----------------------------------------------------


def _key(row: dict[str, int]) -> list[int]:
    return [row["id"]]


def test_page_with_more_rows_gets_a_next_cursor() -> None:
    rows = [{"id": 1}, {"id": 2}, {"id": 3}]  # limit + 1 rows were fetched

    page = build_page(rows, limit=2, cursor_values=_key)

    assert page.items == [{"id": 1}, {"id": 2}]
    assert page.next_cursor is not None
    assert decode_cursor(page.next_cursor, expected_length=1) == [2]


def test_last_page_has_no_next_cursor() -> None:
    page = build_page([{"id": 1}, {"id": 2}], limit=2, cursor_values=_key)

    assert len(page.items) == 2
    assert page.next_cursor is None


def test_empty_result_has_no_next_cursor() -> None:
    page = build_page([], limit=25, cursor_values=_key)

    assert page.items == []
    assert page.next_cursor is None


# ---- query parameters ----------------------------------------------------


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/items")
    async def items(params: PageParamsDep) -> dict[str, int | str | None]:
        return {"limit": params.limit, "cursor": params.cursor}

    with TestClient(app) as test_client:
        yield test_client


def test_default_limit_is_25(client: TestClient) -> None:
    assert DEFAULT_LIMIT == 25
    assert client.get("/items").json() == {"limit": 25, "cursor": None}


def test_limit_and_cursor_are_read_from_the_query(client: TestClient) -> None:
    response = client.get("/items", params={"limit": 100, "cursor": "abc"})

    assert response.json() == {"limit": 100, "cursor": "abc"}


@pytest.mark.parametrize("limit", [0, -1, MAX_LIMIT + 1])
def test_limit_must_be_between_1_and_100(client: TestClient, limit: int) -> None:
    response = client.get("/items", params={"limit": limit})

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"

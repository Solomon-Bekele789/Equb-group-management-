import pytest

from app.core.errors import AppError, ErrorCode
from app.core.pagination import clamp_page_size, decode_cursor, encode_cursor


def test_encode_and_decode_cursor() -> None:
    data = {"id": "123e4567-e89b-12d3-a456-426614174000", "created_at": "2026-10-25T12:00:00Z"}
    cursor = encode_cursor(data)
    assert isinstance(cursor, str)

    decoded = decode_cursor(cursor)
    assert decoded == data


def test_decode_invalid_cursor_raises_app_error() -> None:
    with pytest.raises(AppError) as exc_info:
        decode_cursor("not-a-valid-cursor-!!!")
    assert exc_info.value.code == ErrorCode.INVALID_CURSOR


def test_clamp_page_size() -> None:
    assert clamp_page_size(None) == 25
    assert clamp_page_size(10) == 10
    assert clamp_page_size(0) == 1
    assert clamp_page_size(-5) == 1
    assert clamp_page_size(200) == 100

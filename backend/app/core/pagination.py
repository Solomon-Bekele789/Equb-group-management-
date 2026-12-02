"""Keyset pagination helper (D01 §10).

Lists use ``limit`` (default 25, max 100) and an opaque ``cursor``. Responses
are ``{"items": [...], "next_cursor": "..." | null}``.

How a repository uses it:
1. Decode the cursor into the sort-key values of the last row already seen.
2. Query rows after those values, ordered by the same keys, with ``limit + 1`` rows.
3. Call ``build_page(rows, limit, cursor_values)``. The extra row only tells us
   there is a next page; it is not returned.
"""

import base64
import json
from collections.abc import Callable, Sequence
from typing import Annotated

from fastapi import Depends, Query
from pydantic import BaseModel

from app.core.errors import AppError, ErrorCode

DEFAULT_LIMIT = 25
MAX_LIMIT = 100
MAX_CURSOR_LENGTH = 512

DEFAULT_PAGE_SIZE = DEFAULT_LIMIT
MAX_PAGE_SIZE = MAX_LIMIT


def clamp_page_size(size: int | None) -> int:
    """Clamp a requested page size to the allowed range."""
    if size is None:
        return DEFAULT_LIMIT
    return max(1, min(size, MAX_LIMIT))


type CursorValue = str | int | None


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


class PageParams(BaseModel):
    limit: int = DEFAULT_LIMIT
    cursor: str | None = None


def page_params(
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    cursor: Annotated[str | None, Query(max_length=MAX_CURSOR_LENGTH)] = None,
) -> PageParams:
    return PageParams(limit=limit, cursor=cursor)


PageParamsDep = Annotated[PageParams, Depends(page_params)]


def encode_cursor(values: Sequence[CursorValue]) -> str:
    """Pack sort-key values into an opaque URL-safe string.

    Datetimes and UUIDs must be converted to strings by the caller first.
    """
    raw = json.dumps(list(values), separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _is_cursor_value(value: object) -> bool:
    if value is None:
        return True
    return isinstance(value, (str, int)) and not isinstance(value, bool)


def decode_cursor(cursor: str, *, expected_length: int) -> list[CursorValue]:
    """Read a cursor back. Any problem raises ``INVALID_CURSOR`` (HTTP 400)."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        values = json.loads(base64.urlsafe_b64decode(padded))
    except ValueError:
        raise AppError(ErrorCode.INVALID_CURSOR) from None

    valid = (
        isinstance(values, list)
        and len(values) == expected_length
        and all(_is_cursor_value(v) for v in values)
    )
    if not valid:
        raise AppError(ErrorCode.INVALID_CURSOR)
    return list(values)


def build_page[T](
    rows: Sequence[T],
    limit: int,
    cursor_values: Callable[[T], Sequence[CursorValue]],
) -> Page[T]:
    """Build the response from ``limit + 1`` fetched rows."""
    has_more = len(rows) > limit
    items = list(rows[:limit])
    next_cursor = encode_cursor(cursor_values(items[-1])) if has_more and items else None
    return Page(items=items, next_cursor=next_cursor)

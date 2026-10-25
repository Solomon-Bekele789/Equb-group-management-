"""Keyset pagination (D03 B01).

Cursor-based pagination avoids the problems of OFFSET pagination (skipping
rows under concurrent writes). The cursor encodes the position as a base64
JSON object.
"""

import base64
import json
from typing import Any

from pydantic import BaseModel

from app.core.errors import AppError, ErrorCode


class Page(BaseModel):
    """A page of results with an optional cursor for the next page."""
    items: list[Any]
    next_cursor: str | None = None
    has_more: bool = False


def encode_cursor(values: dict[str, Any]) -> str:
    """Encode pagination position as a URL-safe base64 string."""
    raw = json.dumps(values, sort_keys=True, default=str)
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> dict[str, Any]:
    """Decode a cursor back to its values. Raises INVALID_CURSOR on bad input."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded).decode()
        return json.loads(raw)
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError, KeyError):
        raise AppError(ErrorCode.INVALID_CURSOR)


DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


def clamp_page_size(size: int | None) -> int:
    """Clamp a requested page size to the allowed range."""
    if size is None:
        return DEFAULT_PAGE_SIZE
    return max(1, min(size, MAX_PAGE_SIZE))

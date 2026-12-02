"""Schemas for Search module B17 (D03 B17)."""

from __future__ import annotations

import uuid

from pydantic import Field

from app.core.schemas import ApiModel


class SearchHit(ApiModel):
    type: str
    id: uuid.UUID
    title: str
    subtitle: str | None = None


class GroupSearchResponse(ApiModel):
    query: str
    results: dict[str, list[SearchHit]] = Field(default_factory=dict)

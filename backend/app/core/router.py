"""Public platform endpoints (D03 B01): /health, /ready and /app-config.

These endpoints are public and return nothing beyond what is listed here.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["platform"])


class HealthResponse(BaseModel):
    status: str = "ok"


class ReadyResponse(BaseModel):
    status: str
    database: bool


class AppConfigResponse(BaseModel):
    min_mobile_version: str
    maintenance_message: str | None
    # Public feature flags come from the database in a later step (D06 seed data).
    feature_flags: dict[str, bool] = Field(default_factory=dict)


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness check: the process is running."""
    return HealthResponse()


@router.get("/ready", response_model=ReadyResponse)
async def ready(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReadyResponse:
    """Readiness check: the process can reach the database."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        # The reason goes to the logs only; the public answer stays generic.
        logger.exception("Readiness check failed")
        response.status_code = 503
        return ReadyResponse(status="unavailable", database=False)
    return ReadyResponse(status="ready", database=True)


@router.get("/app-config", response_model=AppConfigResponse)
async def app_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AppConfigResponse:
    return AppConfigResponse(
        min_mobile_version=settings.min_mobile_version,
        maintenance_message=settings.maintenance_message or None,
    )

"""Public platform endpoints (D03 B01): /health, /ready and /app-config.

These endpoints are public and return nothing beyond what is listed here.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.models.platform import AppConfig, FeatureFlag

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
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AppConfigResponse:
    """Public startup configuration (minimum mobile version, maintenance, feature flags)."""
    min_version = settings.min_mobile_version
    maintenance: str | None = settings.maintenance_message or None
    flags: dict[str, bool] = {}

    try:
        flags_res = await session.execute(select(FeatureFlag))
        for flag in flags_res.scalars().all():
            flags[flag.key] = bool(flag.enabled)

        cfg_res = await session.execute(select(AppConfig))
        for cfg in cfg_res.scalars().all():
            if cfg.key == "min_mobile_version" and isinstance(cfg.value, dict):
                val = cfg.value.get("value")
                if isinstance(val, str) and val:
                    min_version = val
            elif cfg.key == "maintenance_message" and isinstance(cfg.value, dict):
                val = cfg.value.get("value")
                if isinstance(val, str) and val:
                    maintenance = val
    except Exception:
        # Gracefully fall back to environment settings if DB is unavailable.
        logger.debug("Falling back to environment settings for /app-config")

    return AppConfigResponse(
        min_mobile_version=min_version,
        maintenance_message=maintenance,
        feature_flags=flags,
    )

"""Public platform endpoints (D03 B01): /health, /ready, and /app-config.

These endpoints are public and return nothing beyond what is listed here.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode

router = APIRouter(tags=["platform"])


class HealthResponse(BaseModel):
    status: str = "ok"


class ReadyResponse(BaseModel):
    status: str = "ok"
    database: str = "connected"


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
async def ready(session: DbSession) -> ReadyResponse:
    """Readiness check: database is reachable."""
    try:
        await session.execute(text("SELECT 1"))
        return ReadyResponse()
    except Exception:  # noqa: BLE001
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            message="Database is not ready",
            status_code=503,
        )


@router.get("/app-config", response_model=AppConfigResponse)
async def app_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AppConfigResponse:
    return AppConfigResponse(
        min_mobile_version=settings.min_mobile_version,
        maintenance_message=settings.maintenance_message or None,
    )

"""Structured JSON logging and Sentry initialization (D01 §10, D09 §8.1, §8.3)."""

from __future__ import annotations

import logging

import sentry_sdk
import structlog

from app.core.config import Settings
from app.core.request_id import request_id_var


def _inject_request_id(
    _logger: object, _method_name: str, event_dict: structlog.types.EventDict
) -> structlog.types.EventDict:
    event_dict.setdefault("request_id", request_id_var.get())
    return event_dict


def configure_observability(settings: Settings) -> None:
    """Configure structlog JSON output and optional Sentry SDK."""
    level = getattr(logging, settings.log_level, logging.INFO)
    logging.basicConfig(level=level, format="%(message)s")

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _inject_request_id,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )

    if settings.sentry_dsn_api:
        sentry_sdk.init(
            dsn=settings.sentry_dsn_api,
            environment=settings.environment,
            traces_sample_rate=0.1 if settings.environment == "production" else 1.0,
            send_default_pii=False,
        )

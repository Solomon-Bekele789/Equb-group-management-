"""Rate limiting configuration using slowapi (D03 B01, D07 §5)."""

from __future__ import annotations

import jwt
from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import get_settings
from app.core.errors import ErrorCode, _error_response


def _rate_limit_key(request: Request) -> str:
    """Rate limit per authenticated subject when present, otherwise per client IP."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:].strip()
        try:
            payload = jwt.decode(token, options={"verify_signature": False})
            sub = payload.get("sub")
            if isinstance(sub, str) and sub:
                return f"user:{sub}"
        except jwt.PyJWTError:
            pass
    return f"ip:{get_remote_address(request)}"


def default_limit() -> str:
    return f"{get_settings().rate_limit_default}/minute"


def auth_limit() -> str:
    return f"{get_settings().rate_limit_auth}/minute"


limiter = Limiter(key_func=_rate_limit_key, default_limits=[default_limit])


async def rate_limit_exceeded_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RateLimitExceeded)
    return _error_response(
        request,
        status_code=429,
        code=ErrorCode.RATE_LIMITED,
        message_key="errors.common.rateLimited",
        message="Too many requests. Please try again soon.",
        headers={"Retry-After": "60"},
    )

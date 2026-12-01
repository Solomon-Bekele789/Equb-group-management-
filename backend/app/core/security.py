"""Access token verification (D02 §7, D07 §2).

Sign-in happens in Supabase Auth. Every API call carries the access token in
``Authorization: Bearer <token>``. Here the API checks the signature against the
project's public keys (JWKS) and the claims ``iss``, ``aud``, ``exp`` and ``sub``.

Roles are never read from the token. Only ``is_platform_admin`` (from the token's
app metadata) and the sign-in strength (``aal``, ``amr``) are used.
Tokens and claims are never written to logs.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode

logger = logging.getLogger(__name__)

# Supabase signs user tokens with an asymmetric key. Anything else is refused,
# so a forged "alg: none" or HMAC token can never pass.
ALLOWED_ALGORITHMS = ("RS256", "ES256")
SUPABASE_AUDIENCE = "authenticated"
CLOCK_SKEW_SECONDS = 10

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


class AuthMethod(BaseModel):
    method: str
    timestamp: int | None = None


class TokenClaims(BaseModel):
    """The few facts the API trusts from a verified token."""

    user_id: UUID
    email: str | None = None
    phone: str | None = None
    is_platform_admin: bool = False
    assurance_level: str = "aal1"  # "aal2" means multi-factor was used
    auth_methods: list[AuthMethod] = Field(default_factory=list)
    expires_at: datetime


def _claims_from_payload(payload: dict[str, Any]) -> TokenClaims:
    """Read the verified payload. Raises ValueError when a claim is malformed."""
    app_metadata = payload.get("app_metadata")
    if not isinstance(app_metadata, dict):
        app_metadata = {}

    methods: list[AuthMethod] = []
    raw_methods = payload.get("amr")
    if isinstance(raw_methods, list):
        for item in raw_methods:
            if isinstance(item, dict) and isinstance(item.get("method"), str):
                timestamp = item.get("timestamp")
                methods.append(
                    AuthMethod(
                        method=item["method"],
                        timestamp=timestamp if isinstance(timestamp, int) else None,
                    )
                )

    return TokenClaims(
        user_id=UUID(str(payload["sub"])),
        email=payload.get("email") or None,
        phone=payload.get("phone") or None,
        # Only a real JSON `true` counts; the string "true" does not.
        is_platform_admin=app_metadata.get("is_platform_admin") is True,
        assurance_level=str(payload.get("aal") or "aal1"),
        auth_methods=methods,
        expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
    )


class JwtVerifier:
    def __init__(
        self,
        *,
        jwks_url: str,
        issuer: str,
        audience: str = SUPABASE_AUDIENCE,
        key_resolver: Callable[[str], Any] | None = None,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        if key_resolver is not None:
            # Tests pass a function that returns a key without any network call.
            self._resolve_key = key_resolver
        else:
            # The client caches the key set, so the JWKS URL is not called on every request.
            self._jwks_client = jwt.PyJWKClient(
                jwks_url, cache_jwk_set=True, lifespan=300, timeout=5
            )
            self._resolve_key = self._resolve_key_from_jwks

    def _resolve_key_from_jwks(self, token: str) -> Any:
        return self._jwks_client.get_signing_key_from_jwt(token).key

    async def verify(self, token: str) -> TokenClaims:
        """Return the claims of a valid token, or raise a 401 ``AppError``."""
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") not in ALLOWED_ALGORITHMS:
                raise jwt.InvalidAlgorithmError("algorithm not allowed")
            # Fetching keys is a blocking call, so it runs in a worker thread.
            key = await asyncio.to_thread(self._resolve_key, token)
            payload = jwt.decode(
                token,
                key,
                algorithms=list(ALLOWED_ALGORITHMS),
                audience=self._audience,
                issuer=self._issuer,
                leeway=CLOCK_SKEW_SECONDS,
                options={"require": ["exp", "sub", "iss", "aud"]},
            )
            return _claims_from_payload(payload)
        except jwt.ExpiredSignatureError:
            raise AppError(ErrorCode.AUTH_TOKEN_EXPIRED, headers=_UNAUTHORIZED_HEADERS) from None
        except PyJWKClientConnectionError:
            # Our own problem (the key server is unreachable), not the user's token.
            logger.error("Could not reach the JWKS endpoint")
            raise AppError(ErrorCode.INTERNAL_ERROR) from None
        except (jwt.InvalidTokenError, PyJWKClientError, ValueError, TypeError, KeyError):
            raise AppError(ErrorCode.AUTH_INVALID_TOKEN, headers=_UNAUTHORIZED_HEADERS) from None


@lru_cache
def get_jwt_verifier() -> JwtVerifier:
    settings = get_settings()
    return JwtVerifier(
        jwks_url=settings.supabase_jwks_url,
        issuer=f"{settings.supabase_url.rstrip('/')}/auth/v1",
    )


_bearer_scheme = HTTPBearer(auto_error=False)


async def get_token_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    verifier: Annotated[JwtVerifier, Depends(get_jwt_verifier)],
) -> TokenClaims:
    """FastAPI dependency: the verified claims of the caller, or a 401 error."""
    if credentials is None:
        raise AppError(ErrorCode.AUTH_INVALID_TOKEN, headers=_UNAUTHORIZED_HEADERS)
    return await verifier.verify(credentials.credentials)

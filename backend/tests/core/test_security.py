import time
import uuid
from collections.abc import Iterator
from typing import Annotated, Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.errors import AppError, ErrorCode, register_exception_handlers
from app.core.security import (
    JwtVerifier,
    TokenClaims,
    get_jwt_verifier,
    get_token_claims,
)

ISSUER = "https://example.supabase.co/auth/v1"
AUDIENCE = "authenticated"
USER_ID = "7f6d3e0e-6b0a-4d63-9d0e-0c5b6f2d4a11"


@pytest.fixture(scope="module")
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def other_rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def ec_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def verifier(rsa_key: rsa.RSAPrivateKey) -> JwtVerifier:
    public_key = rsa_key.public_key()
    return JwtVerifier(
        jwks_url="https://example.invalid/jwks",
        issuer=ISSUER,
        key_resolver=lambda _token: public_key,
    )


def make_token(key: Any, algorithm: str = "RS256", **overrides: Any) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": USER_ID,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 3600,
        "email": "abebe@example.com",
    }
    payload.update(overrides)
    for name in [name for name, value in payload.items() if value is None]:
        del payload[name]  # lets a test remove a claim by passing None
    return jwt.encode(payload, key, algorithm=algorithm, headers={"kid": "test-key"})


async def expect_error(verifier: JwtVerifier, token: str, code: ErrorCode) -> AppError:
    with pytest.raises(AppError) as error:
        await verifier.verify(token)
    assert error.value.code == code
    assert error.value.status_code == (500 if code == ErrorCode.INTERNAL_ERROR else 401)
    return error.value


# ---- valid tokens --------------------------------------------------------


async def test_valid_token_returns_the_claims(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey
) -> None:
    claims = await verifier.verify(make_token(rsa_key, phone="+251911000000"))

    assert claims.user_id == uuid.UUID(USER_ID)
    assert claims.email == "abebe@example.com"
    assert claims.phone == "+251911000000"
    assert claims.is_platform_admin is False
    assert claims.assurance_level == "aal1"


async def test_es256_tokens_are_accepted(ec_key: ec.EllipticCurvePrivateKey) -> None:
    public_key = ec_key.public_key()
    verifier = JwtVerifier(jwks_url="x", issuer=ISSUER, key_resolver=lambda _t: public_key)

    claims = await verifier.verify(make_token(ec_key, algorithm="ES256"))

    assert claims.user_id == uuid.UUID(USER_ID)


async def test_platform_admin_and_mfa_claims_are_read(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey
) -> None:
    token = make_token(
        rsa_key,
        app_metadata={"is_platform_admin": True},
        aal="aal2",
        amr=[{"method": "password", "timestamp": 1000}, {"method": "totp", "timestamp": 1001}],
    )

    claims = await verifier.verify(token)

    assert claims.is_platform_admin is True
    assert claims.assurance_level == "aal2"
    assert [(m.method, m.timestamp) for m in claims.auth_methods] == [
        ("password", 1000),
        ("totp", 1001),
    ]


@pytest.mark.parametrize("value", ["true", 1, "yes", None, False])
async def test_only_a_real_true_makes_a_platform_admin(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey, value: object
) -> None:
    token = make_token(rsa_key, app_metadata={"is_platform_admin": value})

    assert (await verifier.verify(token)).is_platform_admin is False


async def test_empty_email_and_phone_become_none(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey
) -> None:
    claims = await verifier.verify(make_token(rsa_key, email="", phone=""))

    assert claims.email is None
    assert claims.phone is None


# ---- rejected tokens -----------------------------------------------------


async def test_expired_token_is_reported_as_expired(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey
) -> None:
    token = make_token(rsa_key, exp=int(time.time()) - 60)

    error = await expect_error(verifier, token, ErrorCode.AUTH_TOKEN_EXPIRED)
    assert error.headers == {"WWW-Authenticate": "Bearer"}


async def test_wrong_audience_is_rejected(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey
) -> None:
    await expect_error(verifier, make_token(rsa_key, aud="anon"), ErrorCode.AUTH_INVALID_TOKEN)


async def test_wrong_issuer_is_rejected(verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey) -> None:
    token = make_token(rsa_key, iss="https://evil.example/auth/v1")

    await expect_error(verifier, token, ErrorCode.AUTH_INVALID_TOKEN)


async def test_token_signed_with_another_key_is_rejected(
    verifier: JwtVerifier, other_rsa_key: rsa.RSAPrivateKey
) -> None:
    await expect_error(verifier, make_token(other_rsa_key), ErrorCode.AUTH_INVALID_TOKEN)


async def test_unsigned_token_is_rejected(verifier: JwtVerifier) -> None:
    unsigned = jwt.encode(
        {"sub": USER_ID, "iss": ISSUER, "aud": AUDIENCE, "exp": int(time.time()) + 3600},
        None,
        algorithm="none",
    )

    await expect_error(verifier, unsigned, ErrorCode.AUTH_INVALID_TOKEN)


@pytest.mark.parametrize("missing", ["sub", "exp", "iss", "aud"])
async def test_token_without_a_required_claim_is_rejected(
    verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey, missing: str
) -> None:
    token = make_token(rsa_key, **{missing: None})

    await expect_error(verifier, token, ErrorCode.AUTH_INVALID_TOKEN)


async def test_subject_must_be_a_uuid(verifier: JwtVerifier, rsa_key: rsa.RSAPrivateKey) -> None:
    await expect_error(
        verifier, make_token(rsa_key, sub="not-a-uuid"), ErrorCode.AUTH_INVALID_TOKEN
    )


@pytest.mark.parametrize("garbage", ["", "abc", "not.a.jwt", "a.b.c"])
async def test_garbage_is_rejected(verifier: JwtVerifier, garbage: str) -> None:
    await expect_error(verifier, garbage, ErrorCode.AUTH_INVALID_TOKEN)


# ---- the FastAPI dependency ----------------------------------------------


@pytest.fixture
def client(verifier: JwtVerifier) -> Iterator[TestClient]:
    app = FastAPI()
    register_exception_handlers(app)
    app.dependency_overrides[get_jwt_verifier] = lambda: verifier

    @app.get("/whoami")
    async def whoami(
        claims: Annotated[TokenClaims, Depends(get_token_claims)],
    ) -> dict[str, str]:
        return {"user_id": str(claims.user_id)}

    with TestClient(app) as test_client:
        yield test_client


def test_missing_authorization_header_returns_401(client: TestClient) -> None:
    response = client.get("/whoami")

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_INVALID_TOKEN"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_other_authorization_schemes_return_401(client: TestClient) -> None:
    response = client.get("/whoami", headers={"Authorization": "Basic dXNlcjpwYXNz"})

    assert response.status_code == 401


def test_valid_bearer_token_reaches_the_endpoint(
    client: TestClient, rsa_key: rsa.RSAPrivateKey
) -> None:
    response = client.get("/whoami", headers={"Authorization": f"Bearer {make_token(rsa_key)}"})

    assert response.status_code == 200
    assert response.json() == {"user_id": USER_ID}


def test_expired_bearer_token_returns_401_expired(
    client: TestClient, rsa_key: rsa.RSAPrivateKey
) -> None:
    token = make_token(rsa_key, exp=int(time.time()) - 60)

    response = client.get("/whoami", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_TOKEN_EXPIRED"

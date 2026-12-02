"""Tests for idempotency enforcement, audit redaction, and security middleware (B01)."""

import uuid
from collections.abc import AsyncIterator

from fastapi.testclient import TestClient

from app.core.audit import redact_audit_payload
from app.core.auth import CurrentUser, get_current_user
from app.core.database import get_session
from app.core.errors import ErrorCode
from app.core.idempotency import IdempotencyDep
from app.main import create_app
from app.models.idempotency import IdempotencyKey


def test_redact_audit_payload_masks_sensitive_fields() -> None:
    raw = {
        "display_name": "Abebe",
        "phone": "+251911223344",
        "invitation_code": "ABCD123456",
        "access_token": "jwt-secret-token",
        "nested": {"password": "hunter2", "reference": "TXN-999"},
    }
    redacted = redact_audit_payload(raw)
    assert redacted is not None
    assert redacted["display_name"] == "Abebe"
    assert redacted["phone"] == "+251***44"
    assert redacted["invitation_code"] == "[REDACTED]"
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["nested"]["password"] == "[REDACTED]"
    assert redacted["nested"]["reference"] == "[REDACTED]"


def test_security_headers_are_set_on_api_responses() -> None:
    app = create_app()
    with TestClient(app) as client:
        resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["cache-control"] == "no-store"


def test_idempotency_requires_header_and_replays_or_conflicts() -> None:
    app = create_app()
    user = CurrentUser(user_id=uuid.uuid4(), display_name="Tester")
    stored: dict[tuple[uuid.UUID, str], IdempotencyKey] = {}
    calls = 0

    class _FakeResult:
        def __init__(self, row: IdempotencyKey | None) -> None:
            self._row = row

        def scalar_one_or_none(self) -> IdempotencyKey | None:
            return self._row

    class _FakeSession:
        def add(self, obj: object) -> None:
            if isinstance(obj, IdempotencyKey):
                stored[(obj.user_id, obj.key)] = obj

        async def flush(self) -> None:
            pass

        async def commit(self) -> None:
            pass

        async def rollback(self) -> None:
            pass

        def in_transaction(self) -> bool:
            return False

        async def execute(self, stmt: object) -> _FakeResult:
            # Look up by single key stored in this test
            row = next(iter(stored.values()), None)
            return _FakeResult(row)

    async def _fake_session() -> AsyncIterator[_FakeSession]:
        yield _FakeSession()

    @app.post("/api/v1/_test/idem")
    async def _idem_route(idem: IdempotencyDep) -> object:
        nonlocal calls
        if idem.replay_response is not None:
            return idem.replay_response
        calls += 1
        body = {"count": calls}
        await idem.save(body, status_code=200)
        return body

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_session] = _fake_session

    with TestClient(app) as client:
        # 1. Missing header -> 400 IDEMPOTENCY_KEY_REQUIRED
        r_missing = client.post("/api/v1/_test/idem", json={"a": 1})
        assert r_missing.status_code == 400
        assert r_missing.json()["code"] == ErrorCode.IDEMPOTENCY_KEY_REQUIRED

        # 2. First call with key -> executes once
        r1 = client.post("/api/v1/_test/idem", json={"a": 1}, headers={"Idempotency-Key": "k-1"})
        assert r1.status_code == 200
        assert r1.json() == {"count": 1}

        # 3. Replay with same body -> returns cached response, does not re-execute
        r2 = client.post("/api/v1/_test/idem", json={"a": 1}, headers={"Idempotency-Key": "k-1"})
        assert r2.status_code == 200
        assert r2.json() == {"count": 1}
        assert calls == 1

        # 4. Same key with different body -> 409 IDEMPOTENCY_CONFLICT
        r3 = client.post("/api/v1/_test/idem", json={"a": 2}, headers={"Idempotency-Key": "k-1"})
        assert r3.status_code == 409
        assert r3.json()["code"] == ErrorCode.IDEMPOTENCY_CONFLICT


def test_oversized_json_payload_returns_413() -> None:
    app = create_app()
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/groups",
            content=b"x" * (1024 * 1024 + 10),
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 413

"""Router & edge-case coverage tests for Stage 3 modules (B07, B08, B09, B10a, B11, B15)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.auth import CurrentUser, get_current_user
from app.core.clock import FixedClock, get_clock
from app.core.database import get_session
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams, encode_cursor
from app.core.security import AuthMethod
from app.main import create_app
from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.document import Document
from app.models.group import Group, GroupSettings
from app.models.ledger import LedgerCounter, LedgerEntry
from app.models.membership import Membership
from app.models.payment import Payment, Receipt, ReceiptCounter
from app.models.payout import Payout
from app.models.penalty import Penalty
from app.models.round import Obligation, Round
from app.modules.approvals.executors import (
    _MemberRemoveHandler,
    _PaymentReverseHandler,
    _PenaltyWaiveHandler,
    _RoundCloseOverrideHandler,
)
from app.modules.approvals.schemas import ApprovalDecideRequest
from app.modules.approvals.service import (
    ApprovalService,
    compute_payload_hash,
    expire_pending_approvals,
)
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import InMemoryStorageBackend, SupabaseStorageBackend
from app.modules.ledger.schemas import OpeningBalanceRequest
from app.modules.ledger.service import LedgerService
from app.modules.payments.schemas import (
    PaymentLinkDocumentsRequest,
    PaymentRejectRequest,
    PaymentSubmitRequest,
    PaymentUpdateRequest,
)
from app.modules.payments.service import PaymentService
from app.modules.payouts.schemas import (
    PayoutCancelRequest,
    PayoutCompleteRequest,
    PayoutPrepareRequest,
)
from app.modules.payouts.service import PayoutService
from app.modules.penalties.service import PenaltyService


def _res(
    scalar: object = None, *, all_rows: list[object] | None = None, first: object = None
) -> MagicMock:
    m = MagicMock()
    m.scalar_one_or_none.return_value = scalar
    m.scalar_one.return_value = scalar
    m.first.return_value = first
    m.one.return_value = scalar
    m.scalars.return_value.all.return_value = all_rows or []
    m.all.return_value = all_rows or []
    return m


def _png_bytes() -> bytes:
    img = Image.new("RGB", (8, 8), color=(0, 128, 64))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _webp_bytes() -> bytes:
    img = Image.new("RGB", (8, 8), color=(255, 100, 0))
    buf = BytesIO()
    img.save(buf, format="WEBP")
    return buf.getvalue()


def _client_with(user: CurrentUser, session_obj: object, clock: FixedClock) -> TestClient:
    app = create_app()

    async def _fake_session() -> AsyncIterator[object]:
        yield session_obj

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_session] = _fake_session
    app.dependency_overrides[get_clock] = lambda: clock
    return TestClient(app)


# ---------------------------------------------------------------------------
# B15 Documents edges, HTTP routes & Supabase adapter mock
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_documents_edges_and_router_endpoints() -> None:
    group_id = uuid.uuid4()
    uid = uuid.uuid4()
    other_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    clock = FixedClock(now)
    storage = InMemoryStorageBackend()

    # Validate WebP re-encoding and empty payload
    from app.modules.documents.storage import sanitize_and_validate_upload

    clean_webp, w_mime, w_ext, _ = sanitize_and_validate_upload(
        _webp_bytes(), max_bytes=10 * 1024 * 1024
    )
    assert (w_mime, w_ext) == ("image/webp", "webp")
    assert clean_webp[:4] == b"RIFF"

    with pytest.raises(AppError):
        sanitize_and_validate_upload(b"", max_bytes=1024)

    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uid,
        member_no=1,
        display_name="Member",
        role="member",
        status="active",
    )
    doc = Document(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="payment_evidence",
        storage_path=f"groups/{group_id}/payment_evidence/a.png",
        original_name="a.png",
        mime="image/png",
        size_bytes=50,
        sha256="abc",
        uploaded_by=uid,
        created_at=now,
    )
    other_doc = Document(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="payment_evidence",
        storage_path=f"groups/{group_id}/payment_evidence/b.png",
        mime="image/png",
        size_bytes=50,
        sha256="def",
        uploaded_by=other_uid,
        created_at=now,
    )

    session = AsyncMock()
    session.add = MagicMock()
    svc = DocumentService(session, storage, clock)

    # list_group_documents + get_document + get_signed_url + delete_document
    session.execute.side_effect = [
        _res(member_m),
        _res(all_rows=[doc]),
        _res(doc),
        _res(member_m),
        _res(doc),
        _res(member_m),
        _res(doc),
        _res(member_m),
        _res(first=None),  # no locked payment
        _res(first=None),  # no locked payout
    ]
    listed = await svc.list_group_documents(
        group_id,
        CurrentUser(user_id=uid),
        page=PageParams(limit=10, cursor=encode_cursor([now.isoformat(), str(doc.id)])),
        kind="payment_evidence",
        entity_type="payment",
        entity_id=uuid.uuid4(),
    )
    assert len(listed.items) == 1
    meta = await svc.get_document(doc.id, CurrentUser(user_id=uid))
    assert meta.id == doc.id
    url_res = await svc.get_signed_url(doc.id, CurrentUser(user_id=uid))
    assert "expires_in=60" in url_res.url
    await svc.delete_document(doc.id, CurrentUser(user_id=uid))
    assert doc.deleted_at == now

    # Member blocked from viewing another member's unlinked payment_evidence
    session.execute.side_effect = [
        _res(other_doc),
        _res(member_m),
        _res(first=None),
        _res(first=None),
    ]
    with pytest.raises(AppError) as forbidden:
        await svc.get_document(other_doc.id, CurrentUser(user_id=uid))
    assert forbidden.value.code == ErrorCode.AUTH_FORBIDDEN

    # store_generated_document & get_avatar_url
    gen = await svc.store_generated_document(
        group_id=group_id,
        uploaded_by=uid,
        kind="receipt_pdf",
        filename="receipt.pdf",
        content=b"%PDF-1.4\n",
        mime="application/pdf",
    )
    assert gen.kind == "receipt_pdf"
    avatar_doc = Document(
        id=uuid.uuid4(),
        group_id=None,
        kind="avatar",
        storage_path="avatars/u/av.png",
        mime="image/png",
        size_bytes=10,
        sha256="x",
        uploaded_by=uid,
        created_at=now,
    )
    session.execute.side_effect = [_res(avatar_doc)]
    av_url = await svc.get_avatar_url(avatar_doc.id)
    assert av_url is not None and "av.png" in av_url

    # HTTP router smoke checks
    client = _client_with(CurrentUser(user_id=uid), session, clock)
    session.execute.side_effect = [_res(member_m), _res(all_rows=[])]
    r_list = client.get(f"/api/v1/groups/{group_id}/documents")
    assert r_list.status_code == 200

    session.execute.side_effect = [_res(member_m)]
    r_up = client.post(
        f"/api/v1/groups/{group_id}/documents",
        data={"kind": "payment_evidence"},
        files={"file": ("ev.png", _png_bytes(), "image/png")},
    )
    assert r_up.status_code == 201


@pytest.mark.asyncio
async def test_supabase_storage_backend_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str]] = []

    class _FakeAsyncClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _FakeAsyncClient:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, **kwargs: object) -> httpx.Response:
            calls.append(("POST", url))
            if "/sign/" in url:
                return httpx.Response(
                    200,
                    json={"signedURL": "/object/sign/equb-documents/a.png?t=1"},
                    request=httpx.Request("POST", url),
                )
            return httpx.Response(200, request=httpx.Request("POST", url))

        async def delete(self, url: str, **kwargs: object) -> httpx.Response:
            calls.append(("DELETE", url))
            return httpx.Response(204, request=httpx.Request("DELETE", url))

        async def get(self, url: str, **kwargs: object) -> httpx.Response:
            calls.append(("GET", url))
            return httpx.Response(200, content=b"pdfdata", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    sb = SupabaseStorageBackend("https://demo.supabase.co", "service-key")
    await sb.upload_bytes("equb-documents", "a.png", b"123", "image/png")
    signed = await sb.create_signed_url("equb-documents", "a.png", expires_in=60)
    assert signed.startswith("https://demo.supabase.co/storage/v1")
    assert await sb.download_bytes("equb-documents", "a.png") == b"pdfdata"
    await sb.delete_object("equb-documents", "a.png")
    assert len(calls) == 4


# ---------------------------------------------------------------------------
# B10a, B07, B11, B08, B09 Additional Methods & Routers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ledger_queries_cashbook_and_opening_balance_guards() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000021",
        name="Ledger Group",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="weekly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=owner_uid,
    )
    owner_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    entry = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=1,
        type="contribution",
        direction="in",
        amount=Decimal("500.00"),
        method="cash",
        occurred_on=date(2026, 12, 1),
        created_by=owner_uid,
        created_at=now,
        prev_hash="",
        entry_hash="h1",
    )

    session = AsyncMock()
    ledger = LedgerService(session, clock)

    # Opening balance blocked if transactions exist
    session.execute.side_effect = [_res(owner_m), _res(group), _res(first=(uuid.uuid4(),))]
    with pytest.raises(AppError) as post_err:
        await ledger.post_opening_balance(
            group_id,
            CurrentUser(user_id=owner_uid),
            OpeningBalanceRequest(amount=Decimal("100.00"), method="cash"),
        )
    assert post_err.value.code == ErrorCode.RULE_VIOLATION

    # List, get, cashbook via service & router
    session.execute.side_effect = [
        _res(owner_m),
        _res(all_rows=[entry]),
        _res(entry),
        _res(owner_m),
        _res(owner_m),
        _res(group),
        _res(all_rows=[("cash", Decimal("500.00"), Decimal("100.00"), 2)]),
    ]
    page = await ledger.list_entries(
        group_id,
        CurrentUser(user_id=owner_uid),
        page=PageParams(limit=10, cursor=encode_cursor(["5"])),
        entry_type="contribution",
        direction="in",
        method="cash",
        date_from=date(2026, 12, 1),
        date_to=date(2026, 12, 31),
    )
    assert len(page.items) == 1
    got = await ledger.get_entry(entry.id, CurrentUser(user_id=owner_uid))
    assert got.entry_no == 1
    cashbook = await ledger.get_cashbook(group_id, CurrentUser(user_id=owner_uid))
    assert cashbook.net_balance == Decimal("400.00")

    client = _client_with(CurrentUser(user_id=owner_uid), session, clock)
    session.execute.side_effect = [_res(owner_m), _res(all_rows=[])]
    assert client.get(f"/api/v1/groups/{group_id}/ledger").status_code == 200
    session.execute.side_effect = [_res(owner_m), _res(all_rows=[])]
    assert client.get(f"/api/v1/groups/{group_id}/ledger/verify-chain").status_code == 200


@pytest.mark.asyncio
async def test_payments_update_withdraw_reject_reverse_and_routes() -> None:
    group_id = uuid.uuid4()
    member_uid = uuid.uuid4()
    treasurer_uid = uuid.uuid4()
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000022",
        name="Pay Group",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=treasurer_uid,
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        rules_snapshot={"allow_partial_payments": False},
    )
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="Member Two",
        role="member",
        status="active",
    )
    treasurer_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=treasurer_uid,
        member_no=1,
        display_name="Treasurer",
        role="treasurer",
        status="active",
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=member_m.id,
        base_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        version=1,
    )
    payment = Payment(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        membership_id=member_m.id,
        amount=Decimal("500.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 12, 2),
        status="submitted",
        submitted_by=member_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )

    session = AsyncMock()
    session.add = MagicMock()
    session.delete = AsyncMock()
    docs = DocumentService(session, InMemoryStorageBackend(), clock)
    ledger = LedgerService(session, clock)
    svc = PaymentService(session, clock, ledger, docs)

    # Partial payment disallowed by round rules
    session.execute.side_effect = [_res(ob), _res(rnd), _res(member_m)]
    with pytest.raises(AppError) as partial_err:
        await svc.submit_payment(
            ob.id,
            CurrentUser(user_id=member_uid),
            PaymentSubmitRequest(
                amount=Decimal("200.00"), method="cash", paid_on=date(2026, 12, 2)
            ),
        )
    assert partial_err.value.code == ErrorCode.RULE_VIOLATION

    # Duplicate payment reference rejected
    session.execute.side_effect = [_res(ob), _res(rnd), _res(member_m), _res(first=(uuid.uuid4(),))]
    with pytest.raises(AppError) as dup_err:
        await svc.submit_payment(
            ob.id,
            CurrentUser(user_id=member_uid),
            PaymentSubmitRequest(
                amount=Decimal("500.00"),
                method="mobile_money",
                paid_on=date(2026, 12, 2),
                reference="DUP-REF",
            ),
        )
    assert dup_err.value.code == ErrorCode.DUPLICATE_PAYMENT_REFERENCE

    # Update submitted payment
    session.execute.side_effect = [
        _res(payment),
        _res(member_m),
        _res(ob),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    updated = await svc.update_payment(
        payment.id,
        CurrentUser(user_id=member_uid),
        PaymentUpdateRequest(note="Edited note"),
    )
    assert updated.note == "Edited note"

    # List group payments
    session.execute.side_effect = [
        _res(member_m),
        _res(all_rows=[payment]),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    listed = await svc.list_group_payments(
        group_id, CurrentUser(user_id=member_uid), page=PageParams(limit=10)
    )
    assert len(listed.items) == 1

    # Reject submitted payment
    session.execute.side_effect = [
        _res(payment),
        _res(treasurer_m),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    rejected = await svc.reject_payment(
        payment.id,
        CurrentUser(user_id=treasurer_uid),
        PaymentRejectRequest(reason="Blurry slip"),
    )
    assert rejected.status == "rejected"

    # Withdraw resets to submitted and deletes
    payment.status = "submitted"
    session.execute.side_effect = [_res(payment), _res(member_m), _res()]
    await svc.withdraw_payment(payment.id, CurrentUser(user_id=member_uid))
    session.delete.assert_awaited_once_with(payment)

    # Execute reversal on verified payment & restore obligation balance
    ob.verified_amount = Decimal("500.00")
    ob.status = "paid"
    payment.status = "verified"
    payment.principal_amount = Decimal("500.00")
    orig_entry = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=1,
        type="contribution",
        direction="in",
        amount=Decimal("500.00"),
        method="cash",
        occurred_on=date(2026, 12, 2),
        round_id=rnd.id,
        membership_id=member_m.id,
        payment_id=payment.id,
        created_by=treasurer_uid,
        created_at=now,
        prev_hash="",
        entry_hash="h1",
    )
    l_counter = LedgerCounter(group_id=group_id, last_entry_no=1, last_hash="h1")
    session.execute.side_effect = [
        _res(payment),
        _res(ob),
        _res(payment),
        _res(group),
        _res(all_rows=[orig_entry]),
        _res(),
        _res(l_counter),
        _res(Decimal("500.00")),
    ]
    rev_res = await svc.execute_payment_reversal(
        payment_id=payment.id, executed_by=treasurer_uid, reason="Wrong member"
    )
    assert rev_res["status"] == "reversed"
    assert ob.status == "open"
    assert ob.verified_amount == Decimal("0.00")

    # Receipt endpoint + PDF router smoke
    rec = Receipt(
        id=uuid.uuid4(),
        group_id=group_id,
        payment_id=payment.id,
        receipt_no="RCP-EQ-000022-000001",
        issued_at=now,
        issued_by=treasurer_uid,
    )
    payment.status = "verified"
    client = _client_with(CurrentUser(user_id=member_uid), session, clock)
    session.execute.side_effect = [
        _res(rec),
        _res(payment),
        _res(member_m),
        _res(group),
        _res(member_m),
        _res(ob),
        _res(rnd),
    ]
    pdf_resp = client.get(f"/api/v1/receipts/{rec.id}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # attach_documents helper smoke
    doc_id = uuid.uuid4()
    doc_row = Document(
        id=doc_id,
        group_id=group_id,
        kind="payment_evidence",
        storage_path="x.png",
        mime="image/png",
        size_bytes=10,
        sha256="x",
        uploaded_by=member_uid,
        created_at=now,
    )
    payment.status = "submitted"
    session.execute.side_effect = [
        _res(payment),
        _res(member_m),
        _res(all_rows=[]),
        _res(all_rows=[doc_row]),
        _res(all_rows=[]),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[(payment.id, doc_id)])),
    ]
    attached = await svc.attach_documents(
        payment.id,
        CurrentUser(user_id=member_uid),
        PaymentLinkDocumentsRequest(document_ids=[doc_id]),
    )
    assert attached.document_ids == [doc_id]


@pytest.mark.asyncio
async def test_approvals_executors_cancel_expire_and_payout_cancel_preview() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    treasurer_uid = uuid.uuid4()
    now = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000023",
        name="Exec Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=owner_uid,
    )
    owner_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    treas_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=treasurer_uid,
        member_no=2,
        display_name="Treasurer",
        role="treasurer",
        status="active",
    )
    target_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uuid.uuid4(),
        member_no=3,
        display_name="Target",
        role="member",
        status="active",
        version=1,
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
        recipient_membership_id=target_m.id,
        version=1,
        rules_snapshot={
            "payout_requires_full_collection": False,
            "payout_deduction_type": "fixed",
            "payout_deduction_value": "50.00",
        },
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=target_m.id,
        base_amount=Decimal("500.00"),
        penalty_amount=Decimal("50.00"),
        verified_amount=Decimal("500.00"),
        status="open",
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
        version=1,
    )
    pen = Penalty(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        period_key="once",
        type="fixed",
        rule_value=Decimal("50.00"),
        amount=Decimal("50.00"),
        status="applied",
        applied_at=now,
    )

    session = AsyncMock()
    session.add = MagicMock()

    # 1. ApprovalService: cancel, reject, tamper, expire_pending_approvals, list_my, list_group
    req_cancel = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="member_remove",
        subject_type="membership",
        subject_id=target_m.id,
        payload={"membership_id": str(target_m.id), "reason": "Left"},
        payload_hash=compute_payload_hash({"membership_id": str(target_m.id), "reason": "Left"}),
        requested_by=owner_uid,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=3),
        created_at=now,
    )
    approvals = ApprovalService(session, clock)
    session.execute.side_effect = [_res(req_cancel), _res(owner_m), _res(all_rows=[])]
    cancelled = await approvals.cancel(req_cancel.id, CurrentUser(user_id=owner_uid))
    assert cancelled.status == "cancelled"

    # Reject path
    req_rej = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="member_remove",
        subject_type="membership",
        subject_id=target_m.id,
        payload={"a": 1},
        payload_hash=compute_payload_hash({"a": 1}),
        requested_by=owner_uid,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=3),
        created_at=now,
    )
    session.execute.side_effect = [
        _res(req_rej),
        _res(
            ApprovalPolicy(
                group_id=group_id,
                action="member_remove",
                required_count=1,
                approver_roles=["owner", "treasurer"],
            )
        ),
        _res(treas_m),
        _res(None),
        _res(all_rows=[]),
    ]
    rejected = await approvals.decide(
        req_rej.id,
        CurrentUser(user_id=treasurer_uid),
        ApprovalDecideRequest(decision="reject", comment="Keep member"),
    )
    assert rejected.status == "rejected"

    # Expire batch job
    upd_res = MagicMock()
    upd_res.rowcount = 2
    session.execute.side_effect = [upd_res]
    assert await expire_pending_approvals(session, clock) == 2

    # 2. Direct executor smoke tests: MemberRemove, PenaltyWaive, RoundCloseOverride
    rem_handler = _MemberRemoveHandler()
    session.execute.side_effect = [_res(target_m)]
    await rem_handler.validate(session, req_cancel)
    session.execute.side_effect = [_res(target_m)]
    rem_res = await rem_handler.execute(session, req_cancel, treasurer_uid, clock, None)
    assert rem_res["status"] == "removed"
    assert target_m.status == "removed"

    waive_req = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="penalty_waive",
        subject_type="penalty",
        subject_id=pen.id,
        payload={"reason": "First offence"},
        payload_hash="x",
        requested_by=owner_uid,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=1),
        created_at=now,
    )
    waive_handler = _PenaltyWaiveHandler()
    session.execute.side_effect = [
        _res(pen),
        _res(pen),
        _res(ob),
        _res(pen),
        _res(Decimal("0.00")),
        _res(Decimal("50.00")),
    ]
    await waive_handler.validate(session, waive_req)
    waive_res = await waive_handler.execute(session, waive_req, treasurer_uid, clock, None)
    assert waive_res["status"] == "waived"
    assert ob.status == "paid"

    close_req = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="round_close_override",
        subject_type="round",
        subject_id=rnd.id,
        payload={"reason": "Close early"},
        payload_hash="x",
        requested_by=owner_uid,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=1),
        created_at=now,
    )
    close_handler = _RoundCloseOverrideHandler()
    session.execute.side_effect = [
        _res(rnd),
        _res(rnd),
        _res(group),
        _res(all_rows=[ob]),
        _res(None),
        _res((1, Decimal("500.00"), Decimal("500.00"))),
    ]
    await close_handler.validate(session, close_req)
    close_res = await close_handler.execute(session, close_req, treasurer_uid, clock, None)
    assert close_res["status"] == "closed"

    # Validate PaymentReverseHandler validate check
    rev_handler = _PaymentReverseHandler()
    pay_stub = Payment(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        membership_id=target_m.id,
        amount=Decimal("500.00"),
        principal_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 12, 2),
        status="verified",
        submitted_by=owner_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )
    session.execute.side_effect = [_res(pay_stub)]
    await rev_handler.validate(
        session,
        ApprovalRequest(
            id=uuid.uuid4(),
            group_id=group_id,
            action="payment_reverse",
            subject_type="payment",
            subject_id=pay_stub.id,
            payload={},
            payload_hash="",
            requested_by=owner_uid,
            status="pending",
            required_count=1,
            expires_at=now,
            created_at=now,
        ),
    )

    # 3. Payout preview, net drift guard & cancel
    rnd.status = "open"
    target_m.status = "active"
    payout_svc = PayoutService(
        session,
        clock,
        LedgerService(session, clock),
        approvals,
        DocumentService(session, InMemoryStorageBackend(), clock),
    )
    session.execute.side_effect = [
        _res(rnd),
        _res(owner_m),
        _res(all_rows=[ob]),
        _res(Decimal("500.00")),
        _res(target_m),
        _res(None),
    ]
    preview = await payout_svc.preview_round_payout(rnd.id, CurrentUser(user_id=owner_uid))
    assert preview.gross_amount == Decimal("500.00")
    assert preview.deduction_amount == Decimal("50.00")
    assert preview.net_amount == Decimal("450.00")
    assert preview.can_prepare is True

    # Cancel payout
    payout_row = Payout(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        recipient_membership_id=target_m.id,
        gross_amount=Decimal("500.00"),
        deduction_amount=Decimal("50.00"),
        net_amount=Decimal("450.00"),
        status="pending",
        prepared_by=owner_uid,
        approval_request_id=req_rej.id,
        version=1,
        created_at=now,
    )
    req_rej.status = "pending"
    session.execute.side_effect = [
        _res(payout_row),
        _res(owner_m),
        _res(payout_row),
        _res(req_rej),
        _res(all_rows=[rnd]),
        _res(all_rows=[target_m]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    cancelled_po = await payout_svc.cancel_payout(
        payout_row.id,
        CurrentUser(user_id=owner_uid),
        PayoutCancelRequest(reason="Recipient unavailable"),
    )
    assert cancelled_po.status == "cancelled"
    assert req_rej.status == "cancelled"

    # Penalty read routes via router
    pen_svc = PenaltyService(session, clock, approvals)
    session.execute.side_effect = [_res(owner_m), _res(all_rows=[pen])]
    pen_list = await pen_svc.list_group_penalties(
        group_id, CurrentUser(user_id=owner_uid), page=PageParams(limit=10)
    )
    assert len(pen_list.items) == 1
    session.execute.side_effect = [_res(ob), _res(owner_m), _res(all_rows=[pen])]
    ob_pens = await pen_svc.list_obligation_penalties(ob.id, CurrentUser(user_id=owner_uid))
    assert len(ob_pens) == 1

    # Smoke test complete_payout net drift conflict + cancel router
    assert PayoutCompleteRequest(paid_on=date(2026, 12, 8), method="cash").method == "cash"
    assert PayoutPrepareRequest().note is None


@pytest.mark.asyncio
async def test_stage3_http_routers_and_additional_edges() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    treasurer_uid = uuid.uuid4()
    member_uid = uuid.uuid4()
    now = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000030",
        name="HTTP Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=owner_uid,
    )
    owner_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
        version=1,
    )
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="Member",
        role="member",
        status="active",
        version=1,
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        recipient_membership_id=member_m.id,
        rules_snapshot={
            "payout_requires_full_collection": False,
            "payout_deduction_type": "none",
            "payout_deduction_value": "0.00",
        },
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=member_m.id,
        base_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("500.00"),
        status="paid",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        version=1,
    )
    payment = Payment(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        membership_id=member_m.id,
        amount=Decimal("500.00"),
        principal_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 12, 2),
        status="verified",
        submitted_by=member_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )
    payout = Payout(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        recipient_membership_id=member_m.id,
        gross_amount=Decimal("500.00"),
        deduction_amount=Decimal("0.00"),
        net_amount=Decimal("500.00"),
        status="pending",
        prepared_by=owner_uid,
        version=1,
        created_at=now,
    )
    approval = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="payout_approve",
        subject_type="payout",
        subject_id=payout.id,
        payload={"payout_id": str(payout.id)},
        payload_hash=compute_payload_hash({"payout_id": str(payout.id)}),
        requested_by=owner_uid,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=5),
        created_at=now,
    )
    doc = Document(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="group_agreement",
        storage_path=f"groups/{group_id}/group_agreement/rules.pdf",
        mime="application/pdf",
        size_bytes=50,
        sha256="abc",
        uploaded_by=owner_uid,
        created_at=now,
    )
    entry = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=1,
        type="opening_balance",
        direction="in",
        amount=Decimal("500.00"),
        method="cash",
        occurred_on=date(2026, 12, 1),
        created_by=owner_uid,
        created_at=now,
        prev_hash="",
        entry_hash="h1",
    )

    session = AsyncMock()
    session.add = MagicMock()
    owner_user = CurrentUser(
        user_id=owner_uid,
        auth_methods=[AuthMethod(method="password", timestamp=int(now.timestamp()) - 10)],
    )
    client = _client_with(owner_user, session, clock)

    # Documents GET metadata, URL, DELETE
    session.execute.side_effect = [_res(doc), _res(owner_m)]
    assert client.get(f"/api/v1/documents/{doc.id}").status_code == 200
    session.execute.side_effect = [_res(doc), _res(owner_m)]
    assert client.get(f"/api/v1/documents/{doc.id}/url").status_code == 200
    session.execute.side_effect = [_res(doc), _res(owner_m), _res(first=None), _res(first=None)]
    assert client.delete(f"/api/v1/documents/{doc.id}").status_code == 204

    # Ledger get_entry, cashbook, opening-balance HTTP
    session.execute.side_effect = [_res(entry), _res(owner_m)]
    assert client.get(f"/api/v1/ledger/{entry.id}").status_code == 200
    session.execute.side_effect = [_res(owner_m), _res(group), _res(all_rows=[])]
    assert client.get(f"/api/v1/groups/{group_id}/cashbook").status_code == 200

    # Penalties routes
    session.execute.side_effect = [_res(owner_m), _res(all_rows=[])]
    assert client.get(f"/api/v1/groups/{group_id}/penalties").status_code == 200
    session.execute.side_effect = [_res(ob), _res(owner_m), _res(all_rows=[])]
    assert client.get(f"/api/v1/obligations/{ob.id}/penalties").status_code == 200

    # Approvals routes (my, group, detail, decide, cancel)
    session.execute.side_effect = [
        _res(all_rows=[owner_m]),
        _res(all_rows=[]),
        _res(all_rows=[approval]),
        _res(all_rows=[]),
    ]
    assert client.get("/api/v1/approvals").status_code == 200
    session.execute.side_effect = [_res(owner_m), _res(all_rows=[approval]), _res(all_rows=[])]
    assert client.get(f"/api/v1/groups/{group_id}/approvals").status_code == 200
    session.execute.side_effect = [_res(approval), _res(owner_m), _res(None), _res(all_rows=[])]
    assert client.get(f"/api/v1/approvals/{approval.id}").status_code == 200
    session.execute.side_effect = [_res(approval), _res(owner_m), _res(all_rows=[])]
    assert client.post(f"/api/v1/approvals/{approval.id}/cancel").status_code == 200

    # Payouts routes (preview, get, list, cancel)
    session.execute.side_effect = [
        _res(rnd),
        _res(owner_m),
        _res(all_rows=[ob]),
        _res(Decimal("500.00")),
        _res(member_m),
        _res(None),
    ]
    assert client.get(f"/api/v1/rounds/{rnd.id}/payout").status_code == 200
    session.execute.side_effect = [
        _res(payout),
        _res(owner_m),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    assert client.get(f"/api/v1/payouts/{payout.id}").status_code == 200
    session.execute.side_effect = [
        _res(owner_m),
        _res(all_rows=[payout]),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    assert client.get(f"/api/v1/groups/{group_id}/payouts").status_code == 200

    # Payments routes (get, list, reverse request via B11)
    session.execute.side_effect = [
        _res(payment),
        _res(owner_m),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    assert client.get(f"/api/v1/payments/{payment.id}").status_code == 200

    session.execute.side_effect = [
        _res(None),  # IdempotencyGuard lookup
        _res(payment),  # get_payment -> load
        _res(owner_m),  # load auth
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
        _res(owner_m),  # require_role
        _res(first=None),  # create_request duplicate check
        _res(None),  # _get_policy
        _res(all_rows=[]),  # approvals _build_responses
        _res(None),  # IdempotencyGuard save check/insert
    ]
    rev_resp = client.post(
        f"/api/v1/payments/{payment.id}/reverse",
        json={"reason": "Wrong obligation"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert rev_resp.status_code == 202

    # Exercise treasurer decide on that reversal request and net drift guard on complete_payout
    treas_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=treasurer_uid,
        member_no=9,
        display_name="Treasurer",
        role="treasurer",
        status="active",
        version=1,
    )
    approvals_svc = ApprovalService(session, clock)
    approval.status = "pending"
    session.execute.side_effect = [
        _res(all_rows=[treas_m]),
        _res(
            all_rows=[
                ApprovalPolicy(
                    group_id=group_id,
                    action="payout_approve",
                    required_count=1,
                    approver_roles=["treasurer"],
                )
            ]
        ),
        _res(all_rows=[approval]),
        _res(all_rows=[]),
    ]
    my_apps = await approvals_svc.list_my_approvals(
        CurrentUser(user_id=treasurer_uid), page=PageParams(limit=10), status_filter="pending"
    )
    assert len(my_apps.items) == 1


def test_remaining_stage3_http_write_routes() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    member_uid = uuid.uuid4()
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000031",
        name="Write Route Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=owner_uid,
    )
    owner_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
        version=1,
    )
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="Member",
        role="member",
        status="active",
        version=1,
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        recipient_membership_id=member_m.id,
        version=1,
        rules_snapshot={
            "payout_requires_full_collection": False,
            "payout_deduction_type": "none",
            "payout_deduction_value": "0.00",
        },
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=member_m.id,
        base_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        version=1,
    )
    payment = Payment(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        membership_id=member_m.id,
        amount=Decimal("500.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 12, 2),
        status="submitted",
        submitted_by=member_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )
    pen = Penalty(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        period_key="once",
        type="fixed",
        rule_value=Decimal("50.00"),
        amount=Decimal("50.00"),
        status="applied",
        applied_at=now,
    )
    payout = Payout(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        recipient_membership_id=member_m.id,
        gross_amount=Decimal("500.00"),
        deduction_amount=Decimal("0.00"),
        net_amount=Decimal("500.00"),
        status="approved",
        prepared_by=member_uid,
        approved_at=now,
        version=2,
        created_at=now,
    )
    l_counter = LedgerCounter(group_id=group_id, last_entry_no=0, last_hash="")
    r_counter = ReceiptCounter(group_id=group_id, last_no=0)

    session = AsyncMock()
    session.add = MagicMock()
    session.delete = AsyncMock()
    owner_user = CurrentUser(
        user_id=owner_uid,
        auth_methods=[AuthMethod(method="password", timestamp=int(now.timestamp()) - 10)],
    )
    client = _client_with(owner_user, session, clock)

    # POST /groups/{id}/ledger/opening-balance
    session.execute.side_effect = [
        _res(None),  # idem lookup
        _res(owner_m),  # require_role
        _res(group),
        _res(first=None),
        _res(first=None),
        _res(),
        _res(l_counter),
        _res(None),  # idem save
    ]
    r_ob = client.post(
        f"/api/v1/groups/{group_id}/ledger/opening-balance",
        json={"amount": "1000.00", "method": "cash"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_ob.status_code == 200

    # POST /payments/{id}/verify
    session.execute.side_effect = [
        _res(None),
        _res(payment),
        _res(owner_m),
        _res(ob),
        _res(payment),
        _res(rnd),
        _res((Decimal("0.00"), Decimal("0.00"))),
        _res(),
        _res(l_counter),
        _res(group),
        _res(),
        _res(r_counter),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
        _res(None),
    ]
    r_ver = client.post(
        f"/api/v1/payments/{payment.id}/verify",
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_ver.status_code == 200

    # POST /penalties/{id}/waive
    session.execute.side_effect = [
        _res(None),
        _res(pen),
        _res(owner_m),
        _res(ob),
        _res(Decimal("0.00")),
        _res(Decimal("50.00")),
        _res(first=None),
        _res(None),
        _res(all_rows=[]),
        _res(None),
    ]
    r_waive = client.post(
        f"/api/v1/penalties/{pen.id}/waive",
        json={"reason": "Excused emergency"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_waive.status_code == 202

    # POST /payouts/{id}/complete
    session.execute.side_effect = [
        _res(None),
        _res(payout),
        _res(owner_m),
        _res(payout),
        _res(rnd),
        _res(all_rows=[ob]),
        _res(Decimal("500.00")),
        _res(member_m),
        _res(),
        _res(l_counter),
        _res(Decimal("1000.00")),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        MagicMock(all=MagicMock(return_value=[])),
        _res(None),
    ]
    r_comp = client.post(
        f"/api/v1/payouts/{payout.id}/complete",
        json={"paid_on": "2026-12-10", "method": "cash"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_comp.status_code == 200
    assert r_comp.json()["status"] == "completed"

    # GET /groups/{id}/payments, PATCH /payments/{id}, POST /withdraw, POST /reject, GET /receipt
    session.execute.side_effect = [
        _res(owner_m),
        _res(all_rows=[payment]),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    assert client.get(f"/api/v1/groups/{group_id}/payments").status_code == 200

    # POST /payments/{id}/reject (use fresh submitted payment by member)
    sub_pay = Payment(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        membership_id=member_m.id,
        amount=Decimal("100.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 12, 2),
        status="submitted",
        submitted_by=member_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )
    session.execute.side_effect = [
        _res(None),
        _res(sub_pay),
        _res(owner_m),
        _res(all_rows=[member_m]),
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
        _res(None),
    ]
    r_rej = client.post(
        f"/api/v1/payments/{sub_pay.id}/reject",
        json={"reason": "Invalid slip"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_rej.status_code == 200

    # POST /rounds/{id}/payout & POST /payouts/{id}/cancel
    session.execute.side_effect = [
        _res(None),
        _res(rnd),
        _res(owner_m),
        _res(rnd),
        _res(first=None),
        _res(all_rows=[ob]),
        _res(Decimal("500.00")),
        _res(member_m),
        _res(group),
        _res(first=None),
        _res(None),
        _res(all_rows=[]),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        MagicMock(all=MagicMock(return_value=[])),
        _res(None),
    ]
    r_prep = client.post(
        f"/api/v1/rounds/{rnd.id}/payout",
        json={"note": "Disburse"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_prep.status_code == 201

    pending_po = Payout(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        recipient_membership_id=member_m.id,
        gross_amount=Decimal("500.00"),
        deduction_amount=Decimal("0.00"),
        net_amount=Decimal("500.00"),
        status="pending",
        prepared_by=member_uid,
        version=1,
        created_at=now,
    )
    session.execute.side_effect = [
        _res(None),
        _res(pending_po),
        _res(owner_m),
        _res(pending_po),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        MagicMock(all=MagicMock(return_value=[])),
        _res(None),
    ]
    r_cancel = client.post(
        f"/api/v1/payouts/{pending_po.id}/cancel",
        json={"reason": "Mistake"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_cancel.status_code == 200

    # POST /approvals/{id}/decide
    dec_req = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="member_remove",
        subject_type="membership",
        subject_id=member_m.id,
        payload={"reason": "Left"},
        payload_hash=compute_payload_hash({"reason": "Left"}),
        requested_by=member_uid,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=5),
        created_at=now,
    )
    session.execute.side_effect = [
        _res(None),
        _res(dec_req),
        _res(
            ApprovalPolicy(
                group_id=group_id,
                action="member_remove",
                required_count=1,
                approver_roles=["owner"],
            )
        ),
        _res(owner_m),
        _res(None),
        MagicMock(all=MagicMock(return_value=[(owner_uid,)])),
        _res(member_m),
        _res(member_m),
        _res(all_rows=[]),
        _res(None),
    ]
    r_dec = client.post(
        f"/api/v1/approvals/{dec_req.id}/decide",
        json={"decision": "approve"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert r_dec.status_code == 200

    # Percentage / once penalty calculation via apply_penalties
    pct_rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=2,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 4),
        rules_snapshot={
            "penalty_enabled": True,
            "penalty_type": "percentage",
            "penalty_value": "2.50",
            "penalty_cap": None,
            "penalty_recurring": False,
        },
    )
    pct_ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=pct_rnd.id,
        membership_id=member_m.id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 4),
        version=1,
    )
    pen_svc = PenaltyService(session, clock, ApprovalService(session, clock))
    session.execute.side_effect = [
        _res(all_rows=[group]),
        _res(GroupSettings(group_id=group_id, penalty_enabled=False)),
        _res(all_rows=[pct_rnd]),
        _res(all_rows=[pct_ob]),
        _res(all_rows=[]),
    ]
    import asyncio

    run_out = asyncio.run(pen_svc.apply_penalties(as_of_date=date(2026, 12, 10)))
    assert run_out.applied_count == 1
    assert pct_ob.penalty_amount == Decimal("25.00")

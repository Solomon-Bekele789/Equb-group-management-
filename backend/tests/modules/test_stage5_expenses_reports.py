"""Stage 5 tests for B10b (Expenses & Reconciliations) and B16 (Reports & Exports)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.clock import FixedClock, get_clock
from app.core.database import get_session
from app.core.errors import AppError, ErrorCode
from app.main import create_app
from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.document import Document
from app.models.expense import Expense, Reconciliation
from app.models.group import Group
from app.models.ledger import LedgerCounter, LedgerEntry
from app.models.membership import Membership
from app.models.payout import Payout
from app.models.report import ReportJob
from app.models.round import Obligation, Round
from app.models.user import User
from app.modules.approvals.executors import (
    _ExpensePostHandler,
    _LedgerAdjustmentHandler,
)
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import InMemoryStorageBackend
from app.modules.expenses.schemas import (
    ExpenseCreateRequest,
    ReconciliationCreateRequest,
    ReconciliationLineInput,
    ReconciliationResolveRequest,
)
from app.modules.expenses.service import ExpenseReconciliationService
from app.modules.ledger.service import LedgerService
from app.modules.reports.exporters import render_report_pdf, render_report_xlsx
from app.modules.reports.schemas import ReportJobResponse, ReportPayloadResponse
from app.modules.reports.service import ReportService, generate_report_job
from app.modules.rounds.schemas import RoundCloseRequest
from app.modules.rounds.service import RoundService


def _res(
    scalar: object = None, *, all_rows: list[object] | None = None, first: object = None
) -> MagicMock:
    m = MagicMock()
    m.scalar_one_or_none.return_value = scalar
    m.scalar_one.return_value = scalar
    m.scalar.return_value = scalar
    m.first.return_value = first
    m.one.return_value = scalar
    m.scalars.return_value.all.return_value = all_rows or []
    m.all.return_value = all_rows or []
    return m


def _client(session: AsyncMock, user: CurrentUser, clock: FixedClock) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_clock] = lambda: clock
    return TestClient(app)


@pytest.mark.asyncio
async def test_b10b_expense_post_and_reconciliation_flows() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    treasurer_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-500",
        name="Stage 5 Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=4,
        start_date=date(2026, 12, 1),
        due_offset_days=0,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=owner_uid,
        version=1,
    )
    treasurer_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=treasurer_uid,
        member_no=2,
        display_name="Treasurer",
        role="treasurer",
        status="active",
    )
    treasurer_u = CurrentUser(user_id=treasurer_uid, display_name="Treasurer")

    session = AsyncMock()
    session.add = MagicMock()
    storage = InMemoryStorageBackend()
    docs = DocumentService(session, storage, clock)
    ledger = LedgerService(session, clock)
    approvals = ApprovalService(session, clock)
    svc = ExpenseReconciliationService(session, clock, ledger, approvals, docs)

    policy = ApprovalPolicy(
        group_id=group_id, action="expense_post", required_count=1, approver_roles=["owner"]
    )

    # 1. Create pending expense (checks method_balance & creates expense_post approval request)
    session.execute.side_effect = [
        _res(treasurer_m),
        _res(group),
        _res(Decimal("1000.00")),  # ledger.method_balance(cash)
        _res(first=None),  # approvals.create_request existing check
        _res(policy),  # approvals _get_policy
        _res(all_rows=[]),  # approvals _build_responses decisions
        _res(all_rows=[]),  # DocumentLink rows for _build_expense_responses
    ]
    exp_res = await svc.create_expense(
        group_id,
        treasurer_u,
        ExpenseCreateRequest(
            title="Meeting room rental",
            category="ops",
            amount=Decimal("250.00"),
            incurred_on=date(2026, 12, 1),
            method="cash",
        ),
    )
    assert exp_res.status == "pending"
    assert exp_res.amount == Decimal("250.00")
    assert exp_res.approval_request_id is not None

    # 2. Execute _ExpensePostHandler
    exp_orm = Expense(
        id=exp_res.id,
        group_id=group_id,
        title="Meeting room rental",
        category="ops",
        amount=Decimal("250.00"),
        incurred_on=date(2026, 12, 1),
        method="cash",
        status="pending",
        requested_by=treasurer_uid,
        created_at=now,
    )
    counter = LedgerCounter(group_id=group_id, last_entry_no=1, last_hash="h1")
    app_req = ApprovalRequest(
        id=exp_res.approval_request_id,
        group_id=group_id,
        action="expense_post",
        subject_type="expense",
        subject_id=exp_orm.id,
        payload={"expense_id": str(exp_orm.id)},
        payload_hash="hash",
        requested_by=treasurer_uid,
        status="approved",
        required_count=1,
        expires_at=now + timedelta(days=7),
        created_at=now,
    )
    handler = _ExpensePostHandler()
    session.execute.side_effect = [
        _res(exp_orm),  # validate
        _res(exp_orm),  # execute_post Expense lock
        _res(None),  # _lock_counter pg_insert
        _res(counter),  # _lock_counter select for update
        _res(Decimal("1000.00")),  # method_balance check for direction='out'
    ]
    await handler.validate(session, app_req)
    exec_out = await handler.execute(session, app_req, owner_uid, clock, None)
    assert exec_out["status"] == "posted"
    assert exp_orm.status == "posted"
    assert exp_orm.ledger_entry_id is not None

    # 3. Matched vs mismatched reconciliations
    session.execute.side_effect = [
        _res(treasurer_m),
        _res(group),
        _res(Decimal("750.00")),  # cash method_balance = 750
        _res(all_rows=[]),  # ReconciliationLine query on build
    ]
    matched = await svc.create_reconciliation(
        group_id,
        treasurer_u,
        ReconciliationCreateRequest(
            lines=[ReconciliationLineInput(method="cash", counted_amount=Decimal("750.00"))]
        ),
    )
    assert matched.status == "matched"
    assert matched.difference == Decimal("0.00")

    session.execute.side_effect = [
        _res(treasurer_m),
        _res(group),
        _res(Decimal("750.00")),  # cash ledger = 750 vs counted 700
        _res(all_rows=[]),
    ]
    mismatched = await svc.create_reconciliation(
        group_id,
        treasurer_u,
        ReconciliationCreateRequest(
            note="Short 50",
            lines=[ReconciliationLineInput(method="cash", counted_amount=Decimal("700.00"))],
        ),
    )
    assert mismatched.status == "open"
    assert mismatched.difference == Decimal("-50.00")

    # 4. Resolve mismatch via adjustment executor
    rec_orm = Reconciliation(
        id=mismatched.id,
        group_id=group_id,
        as_of=date(2026, 12, 1),
        ledger_balance=Decimal("750.00"),
        counted_total=Decimal("700.00"),
        difference=Decimal("-50.00"),
        status="open",
        created_by=treasurer_uid,
        created_at=now,
    )
    adj_policy = ApprovalPolicy(
        group_id=group_id,
        action="ledger_adjustment",
        required_count=1,
        approver_roles=["owner"],
    )
    session.execute.side_effect = [
        _res(rec_orm),
        _res(treasurer_m),
        _res(first=None),  # approvals existing pending check
        _res(adj_policy),
        _res(all_rows=[]),
    ]
    adj_req = await svc.request_resolution(
        rec_orm.id,
        treasurer_u,
        ReconciliationResolveRequest(resolution="adjustment", method="cash", note="Cash shortage"),
    )
    assert isinstance(adj_req, ApprovalRequestResponse)

    adj_app = ApprovalRequest(
        id=adj_req.id,
        group_id=group_id,
        action="ledger_adjustment",
        subject_type="reconciliation",
        subject_id=rec_orm.id,
        payload={"method": "cash", "memo": "Cash shortage"},
        payload_hash="h",
        requested_by=treasurer_uid,
        status="approved",
        required_count=1,
        expires_at=now + timedelta(days=7),
        created_at=now,
    )
    adj_handler = _LedgerAdjustmentHandler()
    session.execute.side_effect = [
        _res(rec_orm),  # validate
        _res(rec_orm),  # execute_reconciliation_resolution lock
        _res(None),  # _lock_counter pg_insert
        _res(counter),  # _lock_counter select for update
        _res(Decimal("750.00")),  # method_balance check for direction='out'
    ]
    await adj_handler.validate(session, adj_app)
    adj_res = await adj_handler.execute(session, adj_app, owner_uid, clock, None)
    assert adj_res["status"] == "resolved_adjusted"
    assert rec_orm.status == "resolved_adjusted"


@pytest.mark.asyncio
async def test_b10b_round_close_blocked_by_unresolved_reconciliation() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-501",
        name="Rec Block Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        due_offset_days=0,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=owner_uid,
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
        rules_snapshot={"require_reconciliation_on_close": True},
        version=1,
    )
    completed_payout = Payout(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        recipient_membership_id=uuid.uuid4(),
        gross_amount=Decimal("1000.00"),
        deduction_amount=Decimal("0.00"),
        net_amount=Decimal("1000.00"),
        status="completed",
        prepared_by=owner_uid,
        version=1,
    )
    open_rec = Reconciliation(
        id=uuid.uuid4(),
        group_id=group_id,
        as_of=date(2026, 12, 10),
        round_id=rnd.id,
        ledger_balance=Decimal("1000.00"),
        counted_total=Decimal("900.00"),
        difference=Decimal("-100.00"),
        status="open",
        created_by=owner_uid,
    )

    session = AsyncMock()
    session.execute.side_effect = [
        _res(rnd),  # _get_round
        _res(group),  # _get_group
        _res(all_rows=[]),  # obligations (all paid/none open)
        _res(completed_payout),  # completed payout exists
        _res(all_rows=[open_rec]),  # open reconciliation blocks closure!
    ]
    round_svc = RoundService(session, None, clock)
    with pytest.raises(AppError) as exc:
        await round_svc.close_round(
            rnd.id,
            CurrentUser(user_id=owner_uid, display_name="Owner"),
            RoundCloseRequest(override=False),
        )
    assert exc.value.code == ErrorCode.RECONCILIATION_UNRESOLVED


def test_b10b_ledger_adjustment_and_reversal_routes() -> None:
    group_id = uuid.uuid4()
    uid = uuid.uuid4()
    entry_id = uuid.uuid4()
    clock = FixedClock(datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    treasurer_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uid,
        member_no=1,
        display_name="Treasurer",
        role="treasurer",
        status="active",
    )
    policy = ApprovalPolicy(
        group_id=group_id,
        action="ledger_adjustment",
        required_count=1,
        approver_roles=["owner"],
    )
    orig_entry = LedgerEntry(
        id=entry_id,
        group_id=group_id,
        entry_no=1,
        type="adjustment",
        direction="in",
        amount=Decimal("100.00"),
        method="cash",
        occurred_on=date(2026, 12, 1),
        created_by=uid,
        prev_hash="",
        entry_hash="abc",
    )

    group = Group(
        id=group_id,
        group_no="EQ-502",
        name="Adj Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=uid,
        version=1,
    )

    client = _client(session, CurrentUser(user_id=uid, display_name="T"), clock)

    # Adjustment request with Idempotency-Key
    session.execute.side_effect = [
        _res(None),  # IdempotencyKey lookup
        _res(treasurer_m),  # require_role
        _res(group),  # Group timezone lookup
        _res(first=None),  # ApprovalService existing pending check
        _res(policy),  # ApprovalPolicy
        _res(all_rows=[]),  # decisions
        _res(None),  # IdempotencyKey store update
    ]
    r1 = client.post(
        f"/api/v1/groups/{group_id}/ledger/adjustments",
        headers={"Idempotency-Key": "adj-1"},
        json={"direction": "in", "amount": "100.00", "method": "cash", "memo": "Fix bank fee"},
    )
    assert r1.status_code == 202
    assert r1.json()["action"] == "ledger_adjustment"

    # Reversal request
    session.execute.side_effect = [
        _res(None),  # IdempotencyKey lookup
        _res(orig_entry),  # LedgerEntry lookup
        _res(treasurer_m),  # require_role
        _res(first=None),  # existing reversal check
        _res(first=None),  # ApprovalService existing pending check
        _res(policy),  # ApprovalPolicy
        _res(all_rows=[]),  # decisions
        _res(None),  # IdempotencyKey store update
    ]
    r2 = client.post(
        f"/api/v1/ledger/{entry_id}/reverse",
        headers={"Idempotency-Key": "rev-1"},
        json={"reason": "Entered wrong side"},
    )
    assert r2.status_code == 202
    assert r2.json()["action"] == "ledger_adjustment"


@pytest.mark.asyncio
async def test_b16_reports_formats_statement_and_async_jobs() -> None:
    group_id = uuid.uuid4()
    officer_uid = uuid.uuid4()
    member_uid = uuid.uuid4()
    other_member_uid = uuid.uuid4()
    now = datetime(2026, 12, 5, 11, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-516",
        name="የቤተሰብ እቁብ",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        due_offset_days=0,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=officer_uid,
        version=1,
    )
    officer_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=officer_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="አበበ ከበደ",
        role="member",
        status="active",
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        version=1,
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=member_m.id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("1000.00"),
        status="paid",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 7),
        paid_at=datetime(2026, 12, 4, 9, 0, tzinfo=UTC),
        version=1,
    )
    e1 = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=1,
        type="contribution",
        direction="in",
        amount=Decimal("1000.00"),
        method="cash",
        occurred_on=date(2026, 12, 4),
        membership_id=member_m.id,
        round_id=rnd.id,
        created_by=officer_uid,
        prev_hash="",
        entry_hash="h1",
        created_at=now,
    )

    session = AsyncMock()
    session.add = MagicMock()
    storage = InMemoryStorageBackend()
    docs = DocumentService(session, storage, clock)
    svc = ReportService(session, clock, docs)
    officer_u = CurrentUser(user_id=officer_uid, display_name="Owner", language="am")
    user_pref = User(id=officer_uid, display_name="Owner", language="am", calendar="ethiopian")

    # 1. PDF and XLSX exports render validly (including Amharic text)
    sample_payload = ReportPayloadResponse(
        report_type="collection",
        group_id=group_id,
        group_name=group.name,
        currency="ETB",
        generated_at=now,
        columns=["member_name", "verified_amount"],
        rows=[{"member_name": "አበበ ከበደ", "verified_amount": "1000.00"}],
        summary={"total_verified": "1000.00"},
    )
    pdf_bytes = render_report_pdf(sample_payload)
    xlsx_bytes = render_report_xlsx(sample_payload)
    assert pdf_bytes.startswith(b"%PDF-")
    assert xlsx_bytes.startswith(b"PK")

    # 2. Cashbook totals match ledger
    session.execute.side_effect = [
        _res(officer_m),
        _res(group),
        _res(user_pref),
        _res(all_rows=[e1]),
    ]
    cb = await svc.get_cashbook_report(group_id, officer_u)
    assert isinstance(cb, ReportPayloadResponse)
    assert cb.summary["total_in"] == "1000.00"
    assert cb.summary["net_balance"] == "1000.00"

    # 3. Member statement running balance & permission scoping + 3-year range validation
    with pytest.raises(AppError) as err_range:
        await svc.get_member_statement(
            member_m.id,
            officer_u,
            date_from=date(2020, 1, 1),
            date_to=date(2026, 12, 1),
        )
    assert err_range.value.code == ErrorCode.VALIDATION_ERROR

    other_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=other_member_uid,
        member_no=3,
        display_name="Other",
        role="member",
        status="active",
    )
    session.execute.side_effect = [_res(member_m), _res(other_m)]
    with pytest.raises(AppError) as err_perm:
        await svc.get_member_statement(
            member_m.id,
            CurrentUser(user_id=other_member_uid, display_name="Other"),
        )
    assert err_perm.value.code == ErrorCode.AUTH_FORBIDDEN

    session.execute.side_effect = [
        _res(member_m),
        _res(member_m),
        _res(group),
        _res(user_pref),
        _res(all_rows=[e1]),
    ]
    stmt = await svc.get_member_statement(
        member_m.id,
        CurrentUser(user_id=member_uid, display_name="Member"),
    )
    assert isinstance(stmt, ReportPayloadResponse)
    assert stmt.summary["net_contributions_minus_payouts"] == "1000.00"

    # 4. >2,000 rows queues async ReportJob + worker generate_report_job finishes it
    many_obs = [ob] * 2005
    session.execute.side_effect = [
        _res(officer_m),
        _res(group),
        _res(user_pref),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        _res(all_rows=many_obs),
    ]
    job_resp = await svc.get_collection_report(group_id, officer_u, fmt="xlsx")
    assert isinstance(job_resp, ReportJobResponse)
    assert job_resp.status == "queued"

    job_orm = ReportJob(
        id=job_resp.id,
        group_id=group_id,
        requested_by=officer_uid,
        type="collection",
        params={},
        format="xlsx",
        status="queued",
        created_at=now,
    )
    session.execute.side_effect = [
        _res(job_orm),
        _res(group),
        _res(user_pref),
        _res(all_rows=[rnd]),
        _res(all_rows=[member_m]),
        _res(all_rows=[ob]),
    ]
    completed_job = await generate_report_job(session, job_orm.id, clock, docs)
    assert completed_job.status == "completed"
    assert completed_job.document_id is not None
    assert len(storage._objects) == 1

    # 5. Get ReportJob signed URL
    generated_doc = Document(
        id=completed_job.document_id,
        group_id=group_id,
        kind="report",
        storage_path=f"groups/{group_id}/report/test.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        size_bytes=len(xlsx_bytes),
        sha256="abc",
        uploaded_by=officer_uid,
        created_at=now,
    )
    session.execute.side_effect = [
        _res(completed_job),
        _res(officer_m),
        _res(generated_doc),
    ]
    got_job = await svc.get_report_job(completed_job.id, officer_u)
    assert got_job.download_url is not None

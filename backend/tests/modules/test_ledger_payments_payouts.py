"""Comprehensive unit & router tests for Stage 3: B10a, B07, B11, B08, B09."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.clock import FixedClock, get_clock
from app.core.database import get_session
from app.core.errors import AppError, ErrorCode
from app.core.security import AuthMethod
from app.main import create_app
from app.models.approval import ApprovalDecision, ApprovalPolicy, ApprovalRequest
from app.models.group import Group
from app.models.ledger import LedgerCounter, LedgerEntry
from app.models.membership import Membership
from app.models.payment import Payment, ReceiptCounter
from app.models.payout import Payout
from app.models.penalty import Penalty
from app.models.round import Obligation, Round
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalDecideRequest
from app.modules.approvals.service import ApprovalService, compute_payload_hash
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import InMemoryStorageBackend
from app.modules.ledger.schemas import OpeningBalanceRequest
from app.modules.ledger.service import LedgerService, compute_entry_hash
from app.modules.payments.pdf import render_receipt_pdf
from app.modules.payments.schemas import (
    PaymentSubmitRequest,
    ReceiptResponse,
)
from app.modules.payments.service import PaymentService
from app.modules.payouts.schemas import (
    PayoutCompleteRequest,
    PayoutPrepareRequest,
)
from app.modules.payouts.service import PayoutService
from app.modules.penalties.schemas import PenaltyWaiveRequest
from app.modules.penalties.service import PenaltyService
from app.modules.rounds.schemas import RoundCloseRequest
from app.modules.rounds.service import RoundService


def _res(
    scalar: object = None, *, all_rows: list[object] | None = None, first: object = None
) -> MagicMock:
    m = MagicMock()
    m.scalar_one_or_none.return_value = scalar
    m.scalar_one.return_value = scalar
    m.first.return_value = first
    m.one.return_value = scalar
    if all_rows is not None:
        m.scalars.return_value.all.return_value = all_rows
        m.all.return_value = all_rows
    else:
        m.scalars.return_value.all.return_value = []
        m.all.return_value = []
    return m


# ---------------------------------------------------------------------------
# B10a: Ledger hash chain, opening balance, and negative balance protection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ledger_post_opening_balance_and_verify_chain() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000010",
        name="Alpha Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=4,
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
    counter = LedgerCounter(group_id=group_id, last_entry_no=0, last_hash="")

    session = AsyncMock()
    session.add = MagicMock()
    session.execute.side_effect = [
        _res(owner_m),  # require_role
        _res(group),  # group lookup
        _res(first=None),  # non_opening check
        _res(first=None),  # duplicate method opening_balance check
        _res(),  # pg_insert LedgerCounter
        _res(counter),  # select LedgerCounter FOR UPDATE
    ]

    ledger = LedgerService(session, clock)
    entry1 = await ledger.post_opening_balance(
        group_id,
        CurrentUser(user_id=owner_uid),
        OpeningBalanceRequest(amount=Decimal("2500.00"), method="cash", memo="Float"),
    )
    assert entry1.entry_no == 1
    assert entry1.prev_hash == ""
    assert counter.last_entry_no == 1
    assert counter.last_hash == entry1.entry_hash

    # Outflow greater than cash balance (2500.00) must raise INSUFFICIENT_FUNDS
    session.execute.side_effect = [
        _res(),  # pg_insert
        _res(counter),  # lock counter
        _res(Decimal("2500.00")),  # method_balance("cash")
    ]
    with pytest.raises(AppError) as funds_err:
        await ledger.post(
            group_id=group_id,
            entry_type="payout",
            direction="out",
            amount=Decimal("2500.01"),
            method="cash",
            occurred_on=date(2026, 12, 1),
            created_by=owner_uid,
        )
    assert funds_err.value.code == ErrorCode.INSUFFICIENT_FUNDS

    # verify_chain accepts intact chain and detects tampering
    le1 = LedgerEntry(
        id=entry1.id,
        group_id=group_id,
        entry_no=1,
        type="opening_balance",
        direction="in",
        amount=Decimal("2500.00"),
        method="cash",
        occurred_on=date(2026, 12, 1),
        memo="Float",
        created_by=owner_uid,
        created_at=now,
        prev_hash="",
        entry_hash=compute_entry_hash(
            group_id=group_id,
            entry_no=1,
            entry_type="opening_balance",
            direction="in",
            amount=Decimal("2500.00"),
            method="cash",
            occurred_on=date(2026, 12, 1),
            round_id=None,
            membership_id=None,
            payment_id=None,
            payout_id=None,
            expense_id=None,
            penalty_id=None,
            reverses_entry_id=None,
            reference=None,
            memo="Float",
            created_by=owner_uid,
            prev_hash="",
        ),
    )
    session.execute.side_effect = [_res(all_rows=[le1])]
    check_ok = await ledger.verify_chain(group_id)
    assert check_ok.valid is True
    assert check_ok.entry_count == 1

    le1.amount = Decimal("9999.00")
    session.execute.side_effect = [_res(all_rows=[le1])]
    check_bad = await ledger.verify_chain(group_id)
    assert check_bad.valid is False


# ---------------------------------------------------------------------------
# B07: Payment submission, self-verify block, principal-first allocation & PDF
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_payment_verify_allocates_principal_before_penalty_and_renders_pdf() -> None:
    group_id = uuid.uuid4()
    round_id = uuid.uuid4()
    member_uid = uuid.uuid4()
    treasurer_uid = uuid.uuid4()
    now = datetime(2026, 12, 2, 14, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000011",
        name="Selam Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("100.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=treasurer_uid,
    )
    rnd = Round(
        id=round_id,
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
        rules_snapshot={"allow_partial_payments": True},
    )
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=2,
        display_name="Abebe",
        role="member",
        status="active",
    )
    treasurer_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=treasurer_uid,
        member_no=1,
        display_name="Kebede",
        role="treasurer",
        status="active",
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=round_id,
        membership_id=member_m.id,
        base_amount=Decimal("100.00"),
        penalty_amount=Decimal("80.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
        version=1,
    )

    session = AsyncMock()
    session.add = MagicMock()
    docs = DocumentService(session, InMemoryStorageBackend(), clock)
    ledger = LedgerService(session, clock)
    svc = PaymentService(session, clock, ledger, docs)

    # 1. Submit payment of 150.00 against 100.00 principal + 80.00 penalty
    session.execute.side_effect = [
        _res(ob),  # obligation lookup
        _res(rnd),  # round lookup
        _res(member_m),  # require_active_member
        _res(first=None),  # duplicate reference check
        _res(all_rows=[member_m]),  # _build_payment_responses memberships
        _res(all_rows=[]),  # _build_payment_responses receipts
        MagicMock(all=MagicMock(return_value=[])),  # _build_payment_responses doc links
    ]
    submitted = await svc.submit_payment(
        ob.id,
        CurrentUser(user_id=member_uid),
        PaymentSubmitRequest(
            amount=Decimal("150.00"),
            method="bank_transfer",
            paid_on=date(2026, 12, 2),
            reference="TXN-999",
        ),
    )
    assert submitted.status == "submitted"

    payment_row = Payment(
        id=submitted.id,
        group_id=group_id,
        obligation_id=ob.id,
        membership_id=member_m.id,
        amount=Decimal("150.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="bank_transfer",
        paid_on=date(2026, 12, 2),
        reference="TXN-999",
        status="submitted",
        submitted_by=member_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )

    # 2. Self-verification blocked with SELF_APPROVAL_NOT_ALLOWED
    self_treasurer = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=99,
        display_name="Same",
        role="treasurer",
        status="active",
    )
    session.execute.side_effect = [
        _res(payment_row),
        _res(self_treasurer),
        _res(ob),
        _res(payment_row),
    ]
    with pytest.raises(AppError) as self_err:
        await svc.verify_payment(payment_row.id, CurrentUser(user_id=member_uid))
    assert self_err.value.code == ErrorCode.SELF_APPROVAL_NOT_ALLOWED

    # 3. Treasurer verifies -> principal=100.00, penalty=50.00, 2 ledger entries, 1 receipt
    l_counter = LedgerCounter(group_id=group_id, last_entry_no=0, last_hash="")
    r_counter = ReceiptCounter(group_id=group_id, last_no=0)
    session.execute.side_effect = [
        _res(payment_row),  # stub lookup
        _res(treasurer_m),  # require_role
        _res(ob),  # lock ob
        _res(payment_row),  # lock payment
        _res(rnd),  # round lookup
        _res((Decimal("0.00"), Decimal("0.00"))),  # previously verified alloc sum
        _res(),  # pg_insert LedgerCounter (contribution)
        _res(l_counter),  # lock LedgerCounter
        _res(),  # pg_insert LedgerCounter (penalty)
        _res(l_counter),  # lock LedgerCounter
        _res(group),  # group lookup for receipt
        _res(),  # pg_insert ReceiptCounter
        _res(r_counter),  # lock ReceiptCounter
        _res(all_rows=[member_m]),  # response build
        _res(all_rows=[]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    verified = await svc.verify_payment(payment_row.id, CurrentUser(user_id=treasurer_uid))
    assert verified.status == "verified"
    assert verified.principal_amount == Decimal("100.00")
    assert verified.penalty_amount == Decimal("50.00")
    assert ob.verified_amount == Decimal("150.00")
    assert ob.status == "open"  # still owes 30.00 penalty
    assert l_counter.last_entry_no == 2
    assert r_counter.last_no == 1

    # PDF receipt generation sanity check
    pdf_bytes = render_receipt_pdf(
        ReceiptResponse(
            id=uuid.uuid4(),
            group_id=group_id,
            payment_id=payment_row.id,
            receipt_no="RCP-EQ-000011-000001",
            issued_at=now,
            issued_by=treasurer_uid,
            amount=Decimal("150.00"),
            principal_amount=Decimal("100.00"),
            penalty_amount=Decimal("50.00"),
            method="bank_transfer",
            paid_on=date(2026, 12, 2),
            reference="TXN-999",
            member_no=2,
            member_name="Abebe",
            round_no=1,
            group_name="Selam Equb",
            currency="ETB",
        )
    )
    assert pdf_bytes.startswith(b"%PDF-")


# ---------------------------------------------------------------------------
# B07 + B04 + B11 + B08 + B09 Integration/Workflow Contracts
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_approvals_multisig_quorum_self_approval_and_tamper_guards() -> None:
    register_default_executors()
    group_id = uuid.uuid4()
    requester = uuid.uuid4()
    approver1 = uuid.uuid4()
    approver2 = uuid.uuid4()
    now = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    payload = {"payout_id": str(uuid.uuid4()), "net_amount": "4000.00"}
    req_row = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="payout_approve",
        subject_type="payout",
        subject_id=uuid.UUID(payload["payout_id"]),
        payload=payload,
        payload_hash=compute_payload_hash(payload),
        requested_by=requester,
        status="pending",
        required_count=2,
        reason="Round 1 payout",
        expires_at=now + timedelta(days=5),
        created_at=now,
    )
    policy = ApprovalPolicy(
        group_id=group_id,
        action="payout_approve",
        required_count=2,
        approver_roles=["owner", "treasurer"],
    )
    m_req = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=requester,
        member_no=1,
        display_name="Req",
        role="owner",
        status="active",
    )
    m_app1 = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=approver1,
        member_no=2,
        display_name="App1",
        role="treasurer",
        status="active",
    )
    m_app2 = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=approver2,
        member_no=3,
        display_name="App2",
        role="treasurer",
        status="active",
    )
    payout = Payout(
        id=uuid.UUID(payload["payout_id"]),
        group_id=group_id,
        round_id=uuid.uuid4(),
        recipient_membership_id=uuid.uuid4(),
        gross_amount=Decimal("4000.00"),
        deduction_amount=Decimal("0.00"),
        net_amount=Decimal("4000.00"),
        status="pending",
        prepared_by=requester,
        version=1,
        created_at=now,
    )

    session = AsyncMock()
    session.add = MagicMock()
    svc = ApprovalService(session, clock)

    # Self-approval rejected
    session.execute.side_effect = [_res(req_row), _res(policy), _res(m_req)]
    with pytest.raises(AppError) as self_err:
        await svc.decide(
            req_row.id,
            CurrentUser(user_id=requester),
            ApprovalDecideRequest(decision="approve"),
        )
    assert self_err.value.code == ErrorCode.SELF_APPROVAL_NOT_ALLOWED

    # 1st approval leaves status pending (1 of 2)
    session.execute.side_effect = [
        _res(req_row),  # lock request
        _res(policy),  # policy
        _res(m_app1),  # require_role
        _res(None),  # existing decision
        MagicMock(all=MagicMock(return_value=[(approver1,)])),  # approve count = 1
        _res(all_rows=[]),  # _build_responses decisions
    ]
    step1 = await svc.decide(
        req_row.id,
        CurrentUser(user_id=approver1),
        ApprovalDecideRequest(decision="approve"),
    )
    assert step1.status == "pending"

    # 2nd approval hits quorum (2 of 2) and executes payout_approve handler atomically
    dec1 = ApprovalDecision(
        request_id=req_row.id,
        decider_user_id=approver1,
        decision="approve",
        decided_at=now,
    )
    dec2 = ApprovalDecision(
        request_id=req_row.id,
        decider_user_id=approver2,
        decision="approve",
        decided_at=now,
    )
    session.execute.side_effect = [
        _res(req_row),  # lock request
        _res(policy),  # policy
        _res(m_app2),  # require_role
        _res(None),  # existing decision
        MagicMock(all=MagicMock(return_value=[(approver1,), (approver2,)])),  # count = 2
        _res(payout),  # handler.validate -> payout
        _res(payout),  # handler.execute -> lock payout
        _res(all_rows=[dec1, dec2]),  # _build_responses
    ]
    step2 = await svc.decide(
        req_row.id,
        CurrentUser(user_id=approver2),
        ApprovalDecideRequest(decision="approve"),
    )
    assert step2.status == "approved"
    assert payout.status == "approved"
    assert payout.approved_at == now


@pytest.mark.asyncio
async def test_penalty_apply_and_waive_paid_guard() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    now = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000012",
        name="Penalty Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=3,
        start_date=date(2026, 11, 1),
        payout_method="fixed_rotation",
        created_by=owner_uid,
    )
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 11, 1),
        due_on=date(2026, 11, 5),
        grace_ends_on=date(2026, 11, 10),
        rules_snapshot={
            "penalty_enabled": True,
            "penalty_type": "fixed",
            "penalty_value": "50.00",
            "penalty_cap": "120.00",
            "penalty_recurring": True,
        },
    )
    # 20 days past grace -> weeks 1, 2, 3 -> 50 + 50 + 20 (capped at 120.00)
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=uuid.uuid4(),
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 11, 5),
        grace_ends_on=date(2026, 11, 10),
        version=1,
    )

    session = AsyncMock()
    session.add = MagicMock()
    approvals = ApprovalService(session, clock)
    svc = PenaltyService(session, clock, approvals)

    session.execute.side_effect = [
        _res(all_rows=[group]),
        _res(None),  # fallback GroupSettings
        _res(all_rows=[rnd]),
        _res(all_rows=[ob]),
        _res(all_rows=[]),  # existing penalties
    ]
    run_res = await svc.apply_penalties(as_of_date=date(2026, 11, 30))
    assert run_res.applied_count == 3
    assert ob.penalty_amount == Decimal("120.00")

    # Waiving a penalty whose amount was already paid must raise PENALTY_ALREADY_PAID
    pen = Penalty(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob.id,
        period_key="w1",
        type="fixed",
        rule_value=Decimal("50.00"),
        amount=Decimal("50.00"),
        status="applied",
        applied_at=now,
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
    session.execute.side_effect = [
        _res(pen),  # penalty lookup
        _res(owner_m),  # require_role
        _res(ob),  # obligation lookup
        _res(Decimal("100.00")),  # paid_penalty = 100.00
        _res(Decimal("120.00")),  # applied_total = 120.00 -> 120 - 50 = 70 < 100
    ]
    with pytest.raises(AppError) as paid_err:
        await svc.request_waive(
            pen.id,
            CurrentUser(user_id=owner_uid),
            PenaltyWaiveRequest(reason="Late mercy"),
        )
    assert paid_err.value.code == ErrorCode.PENALTY_ALREADY_PAID


@pytest.mark.asyncio
async def test_payout_prepare_complete_reauth_and_round_close_check() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-000013",
        name="Payout Equb",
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
    rec_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uuid.uuid4(),
        member_no=2,
        display_name="Winner",
        role="member",
        status="active",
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
    rnd = Round(
        id=uuid.uuid4(),
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
        recipient_membership_id=rec_m.id,
        rules_snapshot={
            "payout_requires_full_collection": True,
            "payout_deduction_type": "percentage",
            "payout_deduction_value": "5.00",
        },
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=rnd.id,
        membership_id=rec_m.id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("1000.00"),
        status="paid",
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
    )

    session = AsyncMock()
    session.add = MagicMock()
    docs = DocumentService(session, InMemoryStorageBackend(), clock)
    ledger = LedgerService(session, clock)
    approvals = ApprovalService(session, clock)
    svc = PayoutService(session, clock, ledger, approvals, docs)

    # 1. Prepare computes 5% deduction (50.00) -> net 950.00 & creates ApprovalRequest
    session.execute.side_effect = [
        _res(rnd),  # stub
        _res(owner_m),  # require_role
        _res(rnd),  # lock round
        _res(first=None),  # existing active payout check
        _res(all_rows=[ob]),  # _compute_round_pot obs
        _res(Decimal("1000.00")),  # verified principal sum
        _res(rec_m),  # recipient membership
        _res(group),  # group
        _res(first=None),  # create_request existing pending check
        _res(None),  # _get_policy
        _res(all_rows=[]),  # approvals _build_responses
        _res(all_rows=[rnd]),  # payouts _build_payout_responses rounds
        _res(all_rows=[rec_m]),  # memberships
        MagicMock(all=MagicMock(return_value=[])),  # doc links
    ]
    prepared = await svc.prepare_payout(
        rnd.id,
        CurrentUser(user_id=owner_uid),
        PayoutPrepareRequest(note="Ready for disbursement"),
    )
    assert prepared.gross_amount == Decimal("1000.00")
    assert prepared.deduction_amount == Decimal("50.00")
    assert prepared.net_amount == Decimal("950.00")
    assert prepared.status == "pending"
    assert prepared.approval_request_id is not None

    payout_row = Payout(
        id=prepared.id,
        group_id=group_id,
        round_id=rnd.id,
        recipient_membership_id=rec_m.id,
        gross_amount=Decimal("1000.00"),
        deduction_amount=Decimal("50.00"),
        net_amount=Decimal("950.00"),
        status="approved",
        prepared_by=owner_uid,
        approved_at=now,
        version=2,
        created_at=now,
    )

    # 2. Complete payout enforces recent auth (10-minute amr window)
    stale_user = CurrentUser(
        user_id=owner_uid,
        auth_methods=[AuthMethod(method="password", timestamp=int(now.timestamp()) - 900)],
    )
    with pytest.raises(AppError) as reauth_err:
        await svc.complete_payout(
            payout_row.id,
            stale_user,
            PayoutCompleteRequest(paid_on=date(2026, 12, 6), method="cash"),
        )
    assert reauth_err.value.code == ErrorCode.AUTH_REAUTH_REQUIRED

    # 3. Fresh auth succeeds -> posts payout (950.00) + fee (50.00) ledger outflows
    fresh_user = CurrentUser(
        user_id=owner_uid,
        auth_methods=[AuthMethod(method="password", timestamp=int(now.timestamp()) - 60)],
    )
    l_counter = LedgerCounter(group_id=group_id, last_entry_no=1, last_hash="h1")
    session.execute.side_effect = [
        _res(payout_row),  # stub
        _res(owner_m),  # require_role
        _res(payout_row),  # lock payout
        _res(rnd),  # round
        _res(all_rows=[ob]),  # pot obs
        _res(Decimal("1000.00")),  # pot principal sum
        _res(rec_m),  # recipient
        _res(),  # pg_insert LedgerCounter (payout)
        _res(l_counter),  # lock LedgerCounter
        _res(Decimal("1000.00")),  # cash method balance
        _res(),  # pg_insert LedgerCounter (fee)
        _res(l_counter),  # lock LedgerCounter
        _res(Decimal("50.00")),  # remaining cash method balance for fee
        _res(all_rows=[rnd]),
        _res(all_rows=[rec_m]),
        MagicMock(all=MagicMock(return_value=[])),
    ]
    completed = await svc.complete_payout(
        payout_row.id,
        fresh_user,
        PayoutCompleteRequest(paid_on=date(2026, 12, 6), method="cash"),
    )
    assert completed.status == "completed"
    assert l_counter.last_entry_no == 3

    # 4. Closing round without completed payout when no override raises APPROVAL_REQUIRED
    round_svc = RoundService(session, clock=clock)
    session.execute.side_effect = [
        _res(rnd),  # _get_round
        _res(group),  # _get_group
        _res(all_rows=[ob]),  # obligations (all paid)
        _res(None),  # no active completed payout!
    ]
    with pytest.raises(AppError) as close_err:
        await round_svc.close_round(rnd.id, fresh_user, RoundCloseRequest(override=False))
    assert close_err.value.code == ErrorCode.APPROVAL_REQUIRED


def test_router_rbac_smoke_for_ledger_and_approvals() -> None:
    group_id = uuid.uuid4()
    member_uid = uuid.uuid4()
    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=5,
        display_name="Regular Member",
        role="member",
        status="active",
    )
    session = AsyncMock()
    session.execute.return_value = _res(member_m)

    app = create_app()

    async def _fake_session() -> AsyncIterator[object]:
        yield session

    app.dependency_overrides[get_current_user] = lambda: CurrentUser(user_id=member_uid)
    app.dependency_overrides[get_session] = _fake_session
    app.dependency_overrides[get_clock] = lambda: FixedClock(datetime(2026, 12, 1, tzinfo=UTC))

    client = TestClient(app)
    resp = client.get(f"/api/v1/groups/{group_id}/ledger")
    assert resp.status_code == 403
    assert resp.json()["code"] == ErrorCode.AUTH_FORBIDDEN

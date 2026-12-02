"""Concurrency & double-spend safety tests for Stage 3 financial core (D08 §2.4)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser
from app.core.clock import FixedClock
from app.core.errors import AppError, ErrorCode
from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.group import Group
from app.models.ledger import LedgerCounter
from app.models.membership import Membership
from app.models.payment import Payment, ReceiptCounter
from app.models.payout import Payout
from app.models.round import Obligation, Round
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalDecideRequest
from app.modules.approvals.service import ApprovalService, compute_payload_hash
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import InMemoryStorageBackend
from app.modules.ledger.service import LedgerService
from app.modules.payments.service import PaymentService


@pytest.mark.concurrency
@pytest.mark.asyncio
async def test_concurrent_verify_payment_only_succeeds_once() -> None:
    """Two concurrent verifiers targeting the same payment must never double-credit."""
    group_id = uuid.uuid4()
    ob_id = uuid.uuid4()
    round_id = uuid.uuid4()
    submitter_uid = uuid.uuid4()
    v1_uid = uuid.uuid4()
    v2_uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    row_lock = asyncio.Lock()

    group = Group(
        id=group_id,
        group_no="EQ-000099",
        name="Concurrent Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        payout_method="fixed_rotation",
        created_by=v1_uid,
    )
    rnd = Round(
        id=round_id,
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
    )
    ob = Obligation(
        id=ob_id,
        group_id=group_id,
        round_id=round_id,
        membership_id=uuid.uuid4(),
        base_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 12, 2),
        grace_ends_on=date(2026, 12, 3),
        version=1,
    )
    payment = Payment(
        id=uuid.uuid4(),
        group_id=group_id,
        obligation_id=ob_id,
        membership_id=ob.membership_id,
        amount=Decimal("500.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 12, 1),
        status="submitted",
        submitted_by=submitter_uid,
        recorded_for_member=False,
        version=1,
        created_at=now,
    )
    l_counter = LedgerCounter(group_id=group_id, last_entry_no=0, last_hash="")
    r_counter = ReceiptCounter(group_id=group_id, last_no=0)

    def _make_verifier_session(verifier_uid: uuid.UUID) -> AsyncMock:
        ver_m = Membership(
            id=uuid.uuid4(),
            group_id=group_id,
            user_id=verifier_uid,
            member_no=1,
            display_name="Verifier",
            role="treasurer",
            status="active",
        )
        member_m = Membership(
            id=ob.membership_id,
            group_id=group_id,
            user_id=submitter_uid,
            member_no=2,
            display_name="Payer",
            role="member",
            status="active",
        )

        def _res(scalar: object = None, all_rows: list[object] | None = None) -> MagicMock:
            m = MagicMock()
            m.scalar_one_or_none.return_value = scalar
            m.scalar_one.return_value = scalar
            m.one.return_value = scalar
            m.scalars.return_value.all.return_value = all_rows or []
            m.all.return_value = all_rows or []
            return m

        sess = AsyncMock()
        sess.add = MagicMock()
        sess.execute.side_effect = [
            _res(payment),
            _res(ver_m),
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
        ]
        return sess

    async def _run_verify(verifier_uid: uuid.UUID) -> str:
        # Simulate PostgreSQL SELECT ... FOR UPDATE row lock serialization
        async with row_lock:
            sess = _make_verifier_session(verifier_uid)
            svc = PaymentService(
                sess,
                clock,
                LedgerService(sess, clock),
                DocumentService(sess, InMemoryStorageBackend(), clock),
            )
            try:
                await svc.verify_payment(payment.id, CurrentUser(user_id=verifier_uid))
                return "verified"
            except AppError as err:
                return err.code

    results = await asyncio.gather(_run_verify(v1_uid), _run_verify(v2_uid))
    assert sorted(results) == [ErrorCode.PAYMENT_ALREADY_VERIFIED, "verified"]
    assert ob.verified_amount == Decimal("500.00")
    assert l_counter.last_entry_no == 1
    assert r_counter.last_no == 1


@pytest.mark.concurrency
@pytest.mark.asyncio
async def test_concurrent_approval_decide_executes_exactly_once() -> None:
    """Two concurrent approvers deciding a 1-sig request must execute handler only once."""
    register_default_executors()
    group_id = uuid.uuid4()
    requester = uuid.uuid4()
    a1 = uuid.uuid4()
    a2 = uuid.uuid4()
    now = datetime(2026, 12, 1, 11, 0, tzinfo=UTC)
    clock = FixedClock(now)
    row_lock = asyncio.Lock()

    payout_id = uuid.uuid4()
    payload = {"payout_id": str(payout_id)}
    req_row = ApprovalRequest(
        id=uuid.uuid4(),
        group_id=group_id,
        action="payout_approve",
        subject_type="payout",
        subject_id=payout_id,
        payload=payload,
        payload_hash=compute_payload_hash(payload),
        requested_by=requester,
        status="pending",
        required_count=1,
        expires_at=now + timedelta(days=3),
        created_at=now,
    )
    policy = ApprovalPolicy(
        group_id=group_id,
        action="payout_approve",
        required_count=1,
        approver_roles=["owner", "treasurer"],
    )
    payout = Payout(
        id=payout_id,
        group_id=group_id,
        round_id=uuid.uuid4(),
        recipient_membership_id=uuid.uuid4(),
        gross_amount=Decimal("1000.00"),
        deduction_amount=Decimal("0.00"),
        net_amount=Decimal("1000.00"),
        status="pending",
        prepared_by=requester,
        version=1,
        created_at=now,
    )

    async def _run_decide(uid: uuid.UUID) -> str:
        async with row_lock:
            m_app = Membership(
                id=uuid.uuid4(),
                group_id=group_id,
                user_id=uid,
                member_no=2,
                display_name="Approver",
                role="treasurer",
                status="active",
            )

            def _res(scalar: object = None, all_rows: list[object] | None = None) -> MagicMock:
                m = MagicMock()
                m.scalar_one_or_none.return_value = scalar
                m.scalar_one.return_value = scalar
                m.scalars.return_value.all.return_value = all_rows or []
                m.all.return_value = all_rows or []
                return m

            sess = AsyncMock()
            sess.add = MagicMock()
            sess.execute.side_effect = [
                _res(req_row),
                _res(policy),
                _res(m_app),
                _res(None),
                MagicMock(all=MagicMock(return_value=[(uid,)])),
                _res(payout),
                _res(payout),
                _res(all_rows=[]),
            ]
            svc = ApprovalService(sess, clock)
            try:
                await svc.decide(
                    req_row.id,
                    CurrentUser(user_id=uid),
                    ApprovalDecideRequest(decision="approve"),
                )
                return "approved"
            except AppError as err:
                return err.code

    results = await asyncio.gather(_run_decide(a1), _run_decide(a2))
    assert sorted(results) == [ErrorCode.APPROVAL_NOT_PENDING, "approved"]
    assert payout.status == "approved"

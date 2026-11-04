"""Tests for Payments and Receipts module B07 (D03 B07, D08 §2.1, §2.2, §2.3)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser, MemberContext
from app.core.errors import AppError, ErrorCode
from app.models.group import Group, GroupSettings
from app.models.ledger import LedgerCounter
from app.models.payment import Payment, ReceiptCounter
from app.models.round import Obligation, Round
from app.modules.payments.schemas import (
    PaymentRejectRequest,
    PaymentSubmitRequest,
)
from app.modules.payments.service import PaymentService


@pytest.fixture
def test_group() -> Group:
    return Group(
        id=uuid.uuid4(),
        group_no="EQ-000001",
        name="Test Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        rounds_total=5,
        start_date=date(2026, 10, 1),
        due_offset_days=3,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=uuid.uuid4(),
        version=1,
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def group_settings(test_group: Group) -> GroupSettings:
    return GroupSettings(
        group_id=test_group.id,
        penalty_enabled=True,
        penalty_type="fixed",
        penalty_value=Decimal("50.00"),
        penalty_cap=Decimal("200.00"),
        allow_partial_payments=True,
        payout_requires_full_collection=True,
        version=1,
    )


@pytest.fixture
def open_round(test_group: Group) -> Round:
    return Round(
        id=uuid.uuid4(),
        group_id=test_group.id,
        round_no=1,
        status="open",
        opens_on=date(2026, 10, 1),
        due_on=date(2026, 11, 4),
        grace_ends_on=date(2026, 11, 6),
        version=1,
    )


@pytest.mark.asyncio
async def test_submit_payment_member_success(
    test_group: Group,
    group_settings: GroupSettings,
    open_round: Round,
) -> None:
    member_user_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    obligation_id = uuid.uuid4()

    obligation = Obligation(
        id=obligation_id,
        group_id=test_group.id,
        round_id=open_round.id,
        membership_id=membership_id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 11, 4),
        grace_ends_on=date(2026, 11, 6),
        version=1,
    )
    obligation.round = open_round

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    user = CurrentUser(user_id=member_user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=test_group.id,
        membership_id=membership_id,
        role="member",
        status="active",
        member_no=1,
        payout_position=None,
    )

    ob_res = MagicMock()
    ob_res.scalar_one_or_none.return_value = obligation

    grp_res = MagicMock()
    grp_res.scalar_one_or_none.return_value = test_group

    sett_res = MagicMock()
    sett_res.scalar_one.return_value = group_settings

    dup_res = MagicMock()
    dup_res.scalar_one_or_none.return_value = None

    mock_session.execute.side_effect = [ob_res, grp_res, sett_res, dup_res]

    req = PaymentSubmitRequest(
        amount=Decimal("1000.00"),
        method="mobile_money",
        paid_on=date(2026, 11, 2),
        reference="MM-987654",
        note="Round 1 payment",
    )

    resp = await service.submit_payment(obligation_id, req, user, ctx)

    assert resp.amount == Decimal("1000.00")
    assert resp.method == "mobile_money"
    assert resp.reference == "MM-987654"
    assert resp.status == "submitted"
    assert resp.recorded_for_member is False


@pytest.mark.asyncio
async def test_submit_payment_officer_records_for_another(
    test_group: Group,
    group_settings: GroupSettings,
    open_round: Round,
) -> None:
    officer_user_id = test_group.created_by
    officer_membership_id = uuid.uuid4()
    member_id = uuid.uuid4()
    obligation_id = uuid.uuid4()

    obligation = Obligation(
        id=obligation_id,
        group_id=test_group.id,
        round_id=open_round.id,
        membership_id=member_id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 11, 4),
        grace_ends_on=date(2026, 11, 6),
        version=1,
    )
    obligation.round = open_round

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    user = CurrentUser(user_id=officer_user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=test_group.id,
        membership_id=officer_membership_id,
        role="treasurer",
        status="active",
        member_no=1,
        payout_position=None,
    )

    ob_res = MagicMock()
    ob_res.scalar_one_or_none.return_value = obligation

    grp_res = MagicMock()
    grp_res.scalar_one_or_none.return_value = test_group

    sett_res = MagicMock()
    sett_res.scalar_one.return_value = group_settings

    mock_session.execute.side_effect = [ob_res, grp_res, sett_res]

    req = PaymentSubmitRequest(
        amount=Decimal("1000.00"),
        method="cash",
        paid_on=date(2026, 11, 2),
    )

    resp = await service.submit_payment(
        obligation_id,
        req,
        user,
        ctx,
        for_membership_id=member_id,
    )

    assert resp.recorded_for_member is True
    assert resp.status == "submitted"


@pytest.mark.asyncio
async def test_submit_payment_non_officer_cannot_record_for_another(
    test_group: Group,
    open_round: Round,
) -> None:
    member_user_id = uuid.uuid4()
    member_membership_id = uuid.uuid4()
    obligation_id = uuid.uuid4()

    obligation = Obligation(
        id=obligation_id,
        group_id=test_group.id,
        round_id=open_round.id,
        membership_id=uuid.uuid4(),  # belongs to someone else
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 11, 4),
        grace_ends_on=date(2026, 11, 6),
        version=1,
    )
    obligation.round = open_round

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    user = CurrentUser(user_id=member_user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=test_group.id,
        membership_id=member_membership_id,
        role="member",
        status="active",
        member_no=1,
        payout_position=None,
    )

    ob_res = MagicMock()
    ob_res.scalar_one_or_none.return_value = obligation
    grp_res = MagicMock()
    grp_res.scalar_one_or_none.return_value = test_group
    sett_res = MagicMock()
    sett_res.scalar_one.return_value = GroupSettings(
        group_id=test_group.id, allow_partial_payments=True
    )

    mock_session.execute.side_effect = [ob_res, grp_res, sett_res]

    req = PaymentSubmitRequest(
        amount=Decimal("1000.00"),
        method="cash",
        paid_on=date(2026, 11, 2),
    )

    with pytest.raises(AppError) as exc:
        await service.submit_payment(obligation_id, req, user, ctx)
    assert exc.value.code == ErrorCode.AUTH_FORBIDDEN


@pytest.mark.asyncio
async def test_verify_payment_success_and_ledger_receipt(
    test_group: Group,
    open_round: Round,
) -> None:
    officer_user_id = uuid.uuid4()
    payer_user_id = uuid.uuid4()
    submitter_user_id = payer_user_id
    membership_id = uuid.uuid4()
    obligation_id = uuid.uuid4()
    payment_id = uuid.uuid4()

    payment = Payment(
        id=payment_id,
        group_id=test_group.id,
        obligation_id=obligation_id,
        membership_id=membership_id,
        amount=Decimal("1000.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="bank_transfer",
        paid_on=date(2026, 11, 2),
        reference="BANK123",
        status="submitted",
        submitted_by=submitter_user_id,
        recorded_for_member=False,
        version=1,
        created_at=datetime.now(UTC),
    )

    obligation = Obligation(
        id=obligation_id,
        group_id=test_group.id,
        round_id=open_round.id,
        membership_id=membership_id,
        base_amount=Decimal("1000.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("0.00"),
        status="open",
        due_on=date(2026, 11, 4),
        grace_ends_on=date(2026, 11, 6),
        version=1,
    )
    obligation.round = open_round
    payment.obligation = obligation

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    verifier_user = CurrentUser(user_id=officer_user_id, phone="+251911111111")
    verifier_ctx = MemberContext(
        user=verifier_user,
        group_id=test_group.id,
        membership_id=uuid.uuid4(),
        role="treasurer",
        status="active",
        member_no=1,
        payout_position=None,
    )

    # 1. Payment row lock
    p_res = MagicMock()
    p_res.scalar_one_or_none.return_value = payment

    # 2. Payer user_id lookup
    payer_res = MagicMock()
    payer_res.scalar_one_or_none.return_value = payer_user_id

    # 3. Obligation row lock
    ob_res = MagicMock()
    ob_res.scalar_one_or_none.return_value = obligation

    # 4. Group lookup for ledger
    grp_res = MagicMock()
    grp_res.scalar_one_or_none.return_value = test_group

    # 5. LedgerCounter lookup for LedgerService.post
    ledger_counter = LedgerCounter(group_id=test_group.id, last_entry_no=0, last_hash="")
    lc_res = MagicMock()
    lc_res.scalar_one_or_none.return_value = ledger_counter

    # 6. ReceiptCounter lookup
    receipt_counter = ReceiptCounter(group_id=test_group.id, last_no=0)
    rc_res = MagicMock()
    rc_res.scalar_one_or_none.return_value = receipt_counter

    mock_session.execute.side_effect = [p_res, payer_res, ob_res, grp_res, lc_res, rc_res]

    pay_resp, rcpt_resp = await service.verify_payment(payment_id, verifier_user, verifier_ctx)

    assert pay_resp.status == "verified"
    assert pay_resp.verified_by == officer_user_id
    assert pay_resp.principal_amount == Decimal("1000.00")
    assert rcpt_resp.receipt_no == f"{test_group.group_no}-R1"
    assert obligation.status == "paid"
    assert obligation.verified_amount == Decimal("1000.00")


@pytest.mark.asyncio
async def test_verify_payment_self_approval_blocked(
    test_group: Group,
    open_round: Round,
) -> None:
    officer_user_id = test_group.created_by
    payment_id = uuid.uuid4()

    payment = Payment(
        id=payment_id,
        group_id=test_group.id,
        obligation_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        amount=Decimal("1000.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 11, 2),
        status="submitted",
        submitted_by=officer_user_id,  # same officer submitted
        recorded_for_member=False,
        version=1,
        created_at=datetime.now(UTC),
    )

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    user = CurrentUser(user_id=officer_user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=test_group.id,
        membership_id=uuid.uuid4(),
        role="owner",
        status="active",
        member_no=1,
        payout_position=None,
    )

    p_res = MagicMock()
    p_res.scalar_one_or_none.return_value = payment
    mock_session.execute.return_value = p_res

    with pytest.raises(AppError) as exc:
        await service.verify_payment(payment_id, user, ctx)
    assert exc.value.code == ErrorCode.SELF_APPROVAL_NOT_ALLOWED


@pytest.mark.asyncio
async def test_reject_payment_success(test_group: Group) -> None:
    officer_user_id = uuid.uuid4()
    submitter_user_id = uuid.uuid4()
    payment_id = uuid.uuid4()

    payment = Payment(
        id=payment_id,
        group_id=test_group.id,
        obligation_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        amount=Decimal("1000.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 11, 2),
        status="submitted",
        submitted_by=submitter_user_id,
        recorded_for_member=False,
        version=1,
        created_at=datetime.now(UTC),
    )

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    user = CurrentUser(user_id=officer_user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=test_group.id,
        membership_id=uuid.uuid4(),
        role="treasurer",
        status="active",
        member_no=1,
        payout_position=None,
    )

    p_res = MagicMock()
    p_res.scalar_one_or_none.return_value = payment
    mock_session.execute.return_value = p_res

    req = PaymentRejectRequest(reason="Invalid bank reference provided.")
    resp = await service.reject_payment(payment_id, req, user, ctx)

    assert resp.status == "rejected"
    assert resp.rejected_by == officer_user_id
    assert resp.rejection_reason == "Invalid bank reference provided."


@pytest.mark.asyncio
async def test_withdraw_payment_by_submitter(test_group: Group) -> None:
    submitter_user_id = uuid.uuid4()
    payment_id = uuid.uuid4()

    payment = Payment(
        id=payment_id,
        group_id=test_group.id,
        obligation_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        amount=Decimal("1000.00"),
        principal_amount=Decimal("0.00"),
        penalty_amount=Decimal("0.00"),
        method="cash",
        paid_on=date(2026, 11, 2),
        status="submitted",
        submitted_by=submitter_user_id,
        recorded_for_member=False,
        version=1,
        created_at=datetime.now(UTC),
    )

    mock_session = AsyncMock()
    service = PaymentService(mock_session)

    user = CurrentUser(user_id=submitter_user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=test_group.id,
        membership_id=uuid.uuid4(),
        role="member",
        status="active",
        member_no=1,
        payout_position=None,
    )

    p_res = MagicMock()
    p_res.scalar_one_or_none.return_value = payment
    mock_session.execute.return_value = p_res

    resp = await service.withdraw_payment(payment_id, user, ctx)
    assert resp.status == "rejected"
    assert resp.rejection_reason == "Withdrawn by submitter."

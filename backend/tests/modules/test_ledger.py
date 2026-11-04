"""Tests for Ledger module B10a (D03 B10, D08 §2.3, §2.4)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser, MemberContext
from app.core.errors import AppError, ErrorCode
from app.models.group import Group
from app.models.ledger import LedgerCounter, LedgerEntry
from app.modules.ledger.schemas import OpeningBalanceRequest
from app.modules.ledger.service import (
    LedgerService,
    PostLedgerParams,
    _compute_hash,
)


def test_hash_computation_deterministic() -> None:
    fields1 = {"group_id": "1", "amount": "100.00", "entry_no": 1}
    fields2 = {"entry_no": 1, "group_id": "1", "amount": "100.00"}
    h1 = _compute_hash("", fields1)
    h2 = _compute_hash("", fields2)
    assert h1 == h2
    assert len(h1) == 64


@pytest.mark.asyncio
async def test_post_creates_first_entry_and_counter() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()

    # Counter query returns None initially (first use)
    counter_none_res = MagicMock()
    counter_none_res.scalar_one_or_none.return_value = None

    # After add & flush, query returns the newly created counter
    counter = LedgerCounter(group_id=group_id, last_entry_no=0, last_hash="")
    counter_locked_res = MagicMock()
    counter_locked_res.scalar_one.return_value = counter

    mock_session.execute.side_effect = [counter_none_res, counter_locked_res]

    service = LedgerService(mock_session)
    params = PostLedgerParams(
        group_id=group_id,
        entry_type="contribution",
        direction="in",
        amount=Decimal("1500.00"),
        method="mobile_money",
        occurred_on=date(2026, 11, 1),
        created_by=user_id,
        reference="TX12345",
    )

    entry = await service.post(params)

    assert entry.entry_no == 1
    assert entry.prev_hash == ""
    assert entry.entry_hash != ""
    assert counter.last_entry_no == 1
    assert counter.last_hash == entry.entry_hash


@pytest.mark.asyncio
async def test_post_chains_hashes() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()

    prev_hash = "a" * 64
    counter = LedgerCounter(group_id=group_id, last_entry_no=3, last_hash=prev_hash)
    counter_res = MagicMock()
    counter_res.scalar_one_or_none.return_value = counter

    mock_session.execute.return_value = counter_res

    service = LedgerService(mock_session)
    params = PostLedgerParams(
        group_id=group_id,
        entry_type="contribution",
        direction="in",
        amount=Decimal("2000.00"),
        method="cash",
        occurred_on=date(2026, 12, 2),
        created_by=user_id,
    )

    entry = await service.post(params)

    assert entry.entry_no == 4
    assert entry.prev_hash == prev_hash
    assert entry.entry_hash != prev_hash
    assert counter.last_entry_no == 4
    assert counter.last_hash == entry.entry_hash


@pytest.mark.asyncio
async def test_post_opening_balance_owner_success() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="owner",
        status="active",
        member_no=1,
        payout_position=None,
    )

    # Count of existing entries is 0
    count_res = MagicMock()
    count_res.scalar_one.return_value = 0

    # Group exists and is active
    group = Group(
        id=group_id,
        group_no="EQ-000001",
        name="Equb 1",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="weekly",
        rounds_total=5,
        start_date=date(2026, 11, 1),
        due_offset_days=3,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=user_id,
        version=1,
        created_at=datetime.now(UTC),
    )
    grp_res = MagicMock()
    grp_res.scalar_one_or_none.return_value = group

    # Counter query for post()
    counter = LedgerCounter(group_id=group_id, last_entry_no=0, last_hash="")
    counter_res = MagicMock()
    counter_res.scalar_one_or_none.return_value = counter

    mock_session.execute.side_effect = [count_res, grp_res, counter_res]

    service = LedgerService(mock_session)
    req = OpeningBalanceRequest(
        amount=Decimal("10000.00"),
        method="cash",
        occurred_on=date(2026, 11, 1),
        memo="Initial pool funds",
    )

    res = await service.post_opening_balance(group_id, req, user, ctx)

    assert res.amount == Decimal("10000.00")
    assert res.type == "opening_balance"
    assert res.direction == "in"


@pytest.mark.asyncio
async def test_post_opening_balance_forbidden_for_non_owner() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="member",
        status="active",
        member_no=2,
        payout_position=None,
    )

    service = LedgerService(mock_session)
    req = OpeningBalanceRequest(
        amount=Decimal("5000.00"),
        method="cash",
        occurred_on=date(2026, 11, 1),
    )

    with pytest.raises(AppError) as exc_info:
        await service.post_opening_balance(group_id, req, user, ctx)
    assert exc_info.value.code == ErrorCode.AUTH_FORBIDDEN


@pytest.mark.asyncio
async def test_post_opening_balance_fails_if_entries_exist() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="owner",
        status="active",
        member_no=1,
        payout_position=None,
    )

    count_res = MagicMock()
    count_res.scalar_one.return_value = 1  # already has an entry
    mock_session.execute.return_value = count_res

    service = LedgerService(mock_session)
    req = OpeningBalanceRequest(
        amount=Decimal("5000.00"),
        method="cash",
        occurred_on=date(2026, 11, 1),
    )

    with pytest.raises(AppError) as exc_info:
        await service.post_opening_balance(group_id, req, user, ctx)
    assert exc_info.value.code == ErrorCode.RULE_VIOLATION


@pytest.mark.asyncio
async def test_get_cashbook_totals() -> None:
    group_id = uuid.uuid4()
    mock_session = AsyncMock()

    e1 = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=1,
        type="opening_balance",
        direction="in",
        amount=Decimal("5000.00"),
        method="cash",
        occurred_on=date(2026, 11, 1),
        created_by=uuid.uuid4(),
        prev_hash="",
        entry_hash="h1",
    )
    e2 = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=2,
        type="contribution",
        direction="in",
        amount=Decimal("2000.00"),
        method="bank_transfer",
        occurred_on=date(2026, 12, 2),
        created_by=uuid.uuid4(),
        prev_hash="h1",
        entry_hash="h2",
    )
    e3 = LedgerEntry(
        id=uuid.uuid4(),
        group_id=group_id,
        entry_no=3,
        type="expense",
        direction="out",
        amount=Decimal("300.00"),
        method="cash",
        occurred_on=date(2026, 12, 3),
        created_by=uuid.uuid4(),
        prev_hash="h2",
        entry_hash="h3",
    )

    entries_res = MagicMock()
    entries_res.scalars.return_value.all.return_value = [e1, e2, e3]
    mock_session.execute.return_value = entries_res

    service = LedgerService(mock_session)
    cashbook = await service.get_cashbook(group_id)

    assert cashbook.total_in == Decimal("7000.00")
    assert cashbook.total_out == Decimal("300.00")
    assert cashbook.closing_balance == Decimal("6700.00")

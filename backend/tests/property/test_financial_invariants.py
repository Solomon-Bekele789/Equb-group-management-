"""Property-based financial invariants using Hypothesis (D08 §2.3, §4.3)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.money import ZERO, allocate_in_order, format_money, percent_of, quantize_money
from app.modules.payouts.service import compute_payout_amounts
from app.modules.penalties.service import compute_penalty_step_amount

money_pos = st.decimals(
    min_value=Decimal("0.01"),
    max_value=Decimal("500000.00"),
    places=2,
)
money_nonneg = st.decimals(
    min_value=Decimal("0.00"),
    max_value=Decimal("500000.00"),
    places=2,
)
pct_strategy = st.decimals(
    min_value=Decimal("0.00"),
    max_value=Decimal("100.00"),
    places=2,
)


@given(
    cap_principal=money_nonneg,
    cap_penalty=money_nonneg,
    pay_ratio=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1.00"), places=4),
)
def test_allocate_in_order_conserves_money_and_respects_principal_first(
    cap_principal: Decimal,
    cap_penalty: Decimal,
    pay_ratio: Decimal,
) -> None:
    total_cap = quantize_money(cap_principal + cap_penalty)
    if total_cap == ZERO:
        return
    payment = max(Decimal("0.01"), quantize_money(total_cap * pay_ratio))
    if payment > total_cap:
        payment = total_cap

    p_alloc, pen_alloc = allocate_in_order(payment, [cap_principal, cap_penalty])
    assert p_alloc >= ZERO
    assert pen_alloc >= ZERO
    assert p_alloc <= cap_principal
    assert pen_alloc <= cap_penalty
    assert quantize_money(p_alloc + pen_alloc) == payment
    # Penalty only receives allocation once principal capacity is completely filled.
    if pen_alloc > ZERO:
        assert p_alloc == cap_principal


@given(
    base_amount=money_pos,
    rule_val=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("2000.00"), places=2),
    cap=st.one_of(st.none(), money_pos),
    weeks=st.integers(min_value=1, max_value=12),
    penalty_type=st.sampled_from(["fixed", "percentage"]),
)
def test_penalty_accumulation_never_exceeds_cap(
    base_amount: Decimal,
    rule_val: Decimal,
    cap: Decimal | None,
    weeks: int,
    penalty_type: str,
) -> None:
    applied = ZERO
    for _ in range(weeks):
        step = compute_penalty_step_amount(
            penalty_type=penalty_type,
            penalty_value=rule_val,
            base_amount=base_amount,
            penalty_cap=cap,
            already_applied=applied,
        )
        assert step >= ZERO
        applied = quantize_money(applied + step)
    if cap is not None:
        assert applied <= cap


@given(
    gross=money_nonneg,
    deduction_type=st.sampled_from(["none", "fixed", "percentage"]),
    deduction_value=pct_strategy,
)
def test_payout_math_invariant_gross_equals_net_plus_deduction(
    gross: Decimal,
    deduction_type: str,
    deduction_value: Decimal,
) -> None:
    deduction, net = compute_payout_amounts(gross, deduction_type, deduction_value)
    assert deduction >= ZERO
    assert net >= ZERO
    assert deduction <= gross
    assert net <= gross
    assert quantize_money(net + deduction) == gross
    assert format_money(net) == f"{net:.2f}"


def test_ledger_chain_hash_sensitivity() -> None:
    import uuid

    from app.modules.ledger.service import compute_entry_hash

    gid = uuid.uuid4()
    uid = uuid.uuid4()
    h1 = compute_entry_hash(
        group_id=gid,
        entry_no=1,
        entry_type="contribution",
        direction="in",
        amount=Decimal("500.00"),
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
        memo=None,
        created_by=uid,
        prev_hash="",
    )
    h2 = compute_entry_hash(
        group_id=gid,
        entry_no=1,
        entry_type="contribution",
        direction="in",
        amount=Decimal("500.01"),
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
        memo=None,
        created_by=uid,
        prev_hash="",
    )
    assert h1 != h2
    assert len(h1) == 64
    assert percent_of(Decimal("1000.00"), Decimal("2.50")) == Decimal("25.00")


@pytest.mark.parametrize("vector_index", [0, 1])
def test_penalty_step_matches_shared_vectors(vector_index: int) -> None:
    import json
    from pathlib import Path

    vec_path = (
        Path(__file__).resolve().parents[3]
        / "packages"
        / "contracts"
        / "test-vectors"
        / "penalty.json"
    )
    vector = json.loads(vec_path.read_text(encoding="utf-8"))["vectors"][vector_index]

    p_cap = Decimal(vector["penalty_cap"]) if vector["penalty_cap"] is not None else None
    p_val = Decimal(vector["penalty_value"])
    base = Decimal(vector["base_amount"])
    steps: list[str] = []
    applied = ZERO
    loops = vector["weeks_past_grace"] if vector["recurring"] else 1
    for _ in range(loops):
        amt = compute_penalty_step_amount(
            penalty_type=vector["penalty_type"],
            penalty_value=p_val,
            base_amount=base,
            penalty_cap=p_cap,
            already_applied=applied,
        )
        steps.append(format_money(amt))
        applied = quantize_money(applied + amt)
    assert steps == vector["expected_periods"]
    assert format_money(applied) == vector["expected_total"]

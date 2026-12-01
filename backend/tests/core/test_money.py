from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.money import (
    PositiveMoney,
    allocate_in_order,
    format_money,
    parse_money,
    percent_of,
    quantize_money,
    split_evenly,
)
from app.core.schemas import ApiModel

D = Decimal


# ---- quantize and format -------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2.345", "2.35"),  # half up, not banker's rounding
        ("2.344", "2.34"),
        ("0.005", "0.01"),
        ("2.355", "2.36"),
        ("10", "10.00"),
    ],
)
def test_quantize_rounds_half_up(raw: str, expected: str) -> None:
    assert quantize_money(D(raw)) == D(expected)


def test_format_money_always_has_two_decimals() -> None:
    assert format_money(D("1250")) == "1250.00"
    assert format_money(D("0.5")) == "0.50"


# ---- parsing client input ------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1250.00", "1250.00"),
        ("1250", "1250.00"),
        ("0.5", "0.50"),
        (" 5.25 ", "5.25"),
        ("-5.00", "-5.00"),
    ],
)
def test_parse_money_accepts_valid_text(raw: str, expected: str) -> None:
    assert parse_money(raw) == D(expected)


@pytest.mark.parametrize(
    "raw",
    ["12.345", "abc", "", "1e3", "NaN", "Infinity", "1,250.00", "12.", ".5", 12.5, True, None, [1]],
)
def test_parse_money_rejects_bad_input(raw: object) -> None:
    with pytest.raises(ValueError):
        parse_money(raw)


def test_parse_money_rejects_amounts_too_large_for_the_database() -> None:
    assert parse_money("999999999999.99") == D("999999999999.99")
    with pytest.raises(ValueError):
        parse_money("1000000000000.00")


# ---- percentages ---------------------------------------------------------


def test_percent_of_rounds_half_up() -> None:
    assert percent_of(D("100.00"), D("2.5")) == D("2.50")
    assert percent_of(D("33.33"), D("10")) == D("3.33")
    assert percent_of(D("0.05"), D("10")) == D("0.01")  # 0.005 rounds up


# ---- splitting -----------------------------------------------------------


def test_split_evenly_gives_extra_cents_to_first_parts() -> None:
    assert split_evenly(D("100.00"), 3) == [D("33.34"), D("33.33"), D("33.33")]
    assert split_evenly(D("0.01"), 3) == [D("0.01"), D("0.00"), D("0.00")]


def test_split_evenly_needs_at_least_one_part() -> None:
    with pytest.raises(ValueError):
        split_evenly(D("10.00"), 0)


@given(
    cents=st.integers(min_value=-(10**12), max_value=10**12),
    parts=st.integers(min_value=1, max_value=60),
)
def test_split_evenly_never_loses_or_creates_money(cents: int, parts: int) -> None:
    total = D(cents).scaleb(-2)
    pieces = split_evenly(total, parts)
    assert len(pieces) == parts
    assert sum(pieces) == total
    assert max(pieces) - min(pieces) <= D("0.01")


def test_allocate_in_order_fills_principal_before_penalty() -> None:
    assert allocate_in_order(D("150.00"), [D("100.00"), D("80.00")]) == [D("100.00"), D("50.00")]
    assert allocate_in_order(D("60.00"), [D("100.00"), D("80.00")]) == [D("60.00"), D("0.00")]


def test_allocate_in_order_rejects_overpayment() -> None:
    with pytest.raises(ValueError):
        allocate_in_order(D("181.00"), [D("100.00"), D("80.00")])


@given(
    amount_cents=st.integers(min_value=0, max_value=10**8),
    capacity_cents=st.lists(st.integers(min_value=0, max_value=10**8), min_size=1, max_size=5),
)
def test_allocate_in_order_adds_up_or_rejects(amount_cents: int, capacity_cents: list[int]) -> None:
    amount = D(amount_cents).scaleb(-2)
    capacities = [D(c).scaleb(-2) for c in capacity_cents]
    if amount > sum(capacities):
        with pytest.raises(ValueError):
            allocate_in_order(amount, capacities)
        return
    parts = allocate_in_order(amount, capacities)
    assert sum(parts) == amount
    assert all(part <= cap for part, cap in zip(parts, capacities, strict=True))


# ---- pydantic field types ------------------------------------------------


class _Payload(ApiModel):
    amount: PositiveMoney


def test_money_field_reads_a_string_and_writes_a_string() -> None:
    payload = _Payload.model_validate({"amount": "10.5"})
    assert payload.amount == D("10.50")
    assert payload.model_dump(mode="json") == {"amount": "10.50"}


@pytest.mark.parametrize("bad", ["0", "0.00", "-1.00", 10.5, "1.234", "abc"])
def test_positive_money_field_rejects_bad_values(bad: object) -> None:
    with pytest.raises(ValidationError):
        _Payload.model_validate({"amount": bad})

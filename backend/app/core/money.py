"""Money utilities (D01 §10, D03 §1).

Rules:
- Money is always ``Decimal``, never ``float``.
- The database stores NUMERIC(14,2); JSON carries money as a string such as "1250.00".
- Computed amounts (percentages) round half up to 2 decimals.
- Input from clients is rejected, not rounded, when it has more than 2 decimals.
"""

import re
from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, PlainSerializer

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_MONEY = Decimal("999999999999.99")  # largest value NUMERIC(14,2) can hold

_MONEY_TEXT = re.compile(r"^-?\d+(\.\d{1,2})?$")


def quantize_money(value: Decimal) -> Decimal:
    """Round to 2 decimals, half up."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def format_money(value: Decimal) -> str:
    """The JSON form of an amount: always 2 decimals, for example "1250.00"."""
    return f"{quantize_money(value):.2f}"


def parse_money(value: Any) -> Decimal:
    """Read an amount sent by a client. Raises ValueError when it is not valid."""
    if isinstance(value, (bool, float)):
        raise ValueError("money must be sent as a string such as '1250.00'")
    if isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, Decimal):
        amount = value
    elif isinstance(value, str):
        text = value.strip()
        if not _MONEY_TEXT.fullmatch(text):
            raise ValueError("money must look like '1250.00' with at most 2 decimals")
        amount = Decimal(text)
    else:
        raise ValueError("money must be a string")

    if not amount.is_finite():
        raise ValueError("money must be a finite number")
    if amount != quantize_money(amount):
        raise ValueError("money can have at most 2 decimals")
    if abs(amount) > MAX_MONEY:
        raise ValueError("money is too large")
    return quantize_money(amount)


def percent_of(amount: Decimal, percent: Decimal) -> Decimal:
    """``percent`` percent of ``amount``, rounded half up (used for penalties)."""
    return quantize_money(amount * percent / Decimal(100))


def split_evenly(total: Decimal, parts: int) -> list[Decimal]:
    """Split ``total`` into ``parts`` amounts that add up to exactly ``total``.

    Extra cents go to the first parts, one cent each, so no money is lost or
    created by rounding.
    """
    if parts < 1:
        raise ValueError("parts must be at least 1")
    total = quantize_money(total)
    sign = -1 if total < 0 else 1
    cents = int(abs(total).scaleb(2))
    base, remainder = divmod(cents, parts)
    return [
        Decimal(sign * (base + (1 if index < remainder else 0))).scaleb(-2)
        for index in range(parts)
    ]


def allocate_in_order(amount: Decimal, capacities: Sequence[Decimal]) -> list[Decimal]:
    """Fill buckets in order, each up to its capacity.

    Example: a payment of 150.00 against capacities [100.00, 80.00]
    (principal, then penalty) gives [100.00, 50.00].

    Raises ValueError when the amount is more than all capacities together;
    the payment service turns that into an OVERPAYMENT error.
    """
    remaining = quantize_money(amount)
    if remaining < 0:
        raise ValueError("amount cannot be negative")
    result: list[Decimal] = []
    for capacity in capacities:
        take = min(remaining, quantize_money(capacity))
        result.append(take)
        remaining -= take
    if remaining > 0:
        raise ValueError("amount is more than the total capacity")
    return result


def _must_be_positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("amount must be greater than 0")
    return value


# Pydantic field types for request and response schemas.
# Input: a string like "1250.00". Output (JSON): a string with 2 decimals.
Money = Annotated[
    Decimal,
    BeforeValidator(parse_money),
    PlainSerializer(format_money, return_type=str, when_used="json"),
]

PositiveMoney = Annotated[Money, AfterValidator(_must_be_positive)]


def derive_payment_state(
    status: str,
    verified_amount: Decimal,
    base_amount: Decimal,
    penalty_amount: Decimal,
    due_on: date,
    grace_ends_on: date,
    today: date,
) -> str:
    """Derive obligation payment state (D06 §2).

    Rules:
    - 'cancelled' if obligation status is cancelled.
    - 'paid' if verified_amount >= base_amount + penalty_amount.
    - 'partial' if verified_amount > 0 and today <= due_on.
    - 'pending' if verified_amount == 0 and today <= due_on.
    - 'late' if today > due_on and today <= grace_ends_on.
    - 'overdue' if today > grace_ends_on.
    """
    if status == "cancelled":
        return "cancelled"
    if verified_amount >= (base_amount + penalty_amount):
        return "paid"
    if verified_amount > Decimal("0.00") and today <= due_on:
        return "partial"
    if verified_amount == Decimal("0.00") and today <= due_on:
        return "pending"
    if today > due_on and today <= grace_ends_on:
        return "late"
    if today > grace_ends_on:
        return "overdue"
    return "pending"

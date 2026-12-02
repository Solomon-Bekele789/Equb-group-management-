"""Verify backend utilities against shared test vectors in packages/contracts/test-vectors/ (D08 §4.3)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.core.calendar import ethiopian_to_gregorian, gregorian_to_ethiopian
from app.core.money import derive_payment_state, format_money, quantize_money, split_evenly

VECTORS_DIR = Path(__file__).resolve().parents[3] / "packages" / "contracts" / "test-vectors"


def test_shared_calendar_vectors() -> None:
    data = json.loads((VECTORS_DIR / "calendar.json").read_text(encoding="utf-8"))
    for vec in data["vectors"]:
        eth = vec["ethiopian"]
        greg = date.fromisoformat(vec["gregorian"])
        assert ethiopian_to_gregorian(eth["year"], eth["month"], eth["day"]) == greg
        assert gregorian_to_ethiopian(greg) == (eth["year"], eth["month"], eth["day"])


def test_shared_money_vectors() -> None:
    data = json.loads((VECTORS_DIR / "money.json").read_text(encoding="utf-8"))
    for item in data["rounding"]:
        assert format_money(quantize_money(Decimal(item["input"]))) == item["expected"]
    for item in data["split_evenly"]:
        parts = split_evenly(Decimal(item["total"]), int(item["parts"]))
        assert [format_money(p) for p in parts] == item["expected"]


def test_shared_payment_state_vectors() -> None:
    data = json.loads((VECTORS_DIR / "payment-state.json").read_text(encoding="utf-8"))
    for vec in data["vectors"]:
        actual = derive_payment_state(
            status=vec["status"],
            verified_amount=Decimal(vec["verified_amount"]),
            base_amount=Decimal(vec["base_amount"]),
            penalty_amount=Decimal(vec["penalty_amount"]),
            due_on=date.fromisoformat(vec["due_on"]),
            grace_ends_on=date.fromisoformat(vec["grace_ends_on"]),
            today=date.fromisoformat(vec["today"]),
        )
        assert actual == vec["expected"]

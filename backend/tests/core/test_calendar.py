from datetime import date

import pytest

from app.core.calendar import (
    add_ethiopian_months,
    add_gregorian_months,
    ethiopian_to_gregorian,
    generate_round_dates,
    gregorian_to_ethiopian,
)


@pytest.mark.parametrize(
    ("eth", "greg"),
    [
        ((2016, 1, 1), date(2023, 9, 12)),
        ((2015, 13, 6), date(2023, 9, 11)),
        ((2018, 1, 1), date(2025, 9, 11)),
        ((2019, 1, 1), date(2026, 9, 11)),
        ((2019, 2, 14), date(2026, 10, 24)),
    ],
)
def test_ethiopian_calendar_shared_test_vectors(
    eth: tuple[int, int, int], greg: date
) -> None:
    assert ethiopian_to_gregorian(*eth) == greg
    assert gregorian_to_ethiopian(greg) == eth


def test_add_gregorian_months_clamps_to_last_day() -> None:
    jan_31 = date(2024, 1, 31)  # 2024 is a leap year
    feb = add_gregorian_months(jan_31, 1)
    assert feb == date(2024, 2, 29)

    apr = add_gregorian_months(jan_31, 3)
    assert apr == date(2024, 4, 30)


def test_add_ethiopian_months_clamps_pagume() -> None:
    # 2016-10-01 Gregorian is 21 Meskerem 2019 Ethiopian (month 1, day 21)
    # When we advance by 12 months, we land in Pagume (month 13).
    # Month 13 has 5 days in 2019 (2019 % 4 = 3? 2019 % 4 is 3, so leap year has 6 days).
    # Day 21 clamped to Pagume length = 6 days.
    start = date(2026, 10, 1)
    pagume_date = add_ethiopian_months(start, 12)
    ey, em, ed = gregorian_to_ethiopian(pagume_date)
    assert em == 13
    assert ed <= 6


def test_generate_round_dates_weekly() -> None:
    start = date(2026, 1, 1)
    rounds = generate_round_dates(
        start_date=start,
        rounds_total=3,
        frequency="weekly",
        due_offset_days=1,
        grace_days=2,
    )
    assert len(rounds) == 3
    assert rounds[0] == (date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 4))
    assert rounds[1] == (date(2026, 1, 8), date(2026, 1, 9), date(2026, 1, 11))
    assert rounds[2] == (date(2026, 1, 15), date(2026, 1, 16), date(2026, 1, 18))

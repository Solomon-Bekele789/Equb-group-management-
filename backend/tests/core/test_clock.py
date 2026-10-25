from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.core.clock import FixedClock, SystemClock, today_in


def test_system_clock_returns_aware_utc_time() -> None:
    now = SystemClock().now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_fixed_clock_rejects_naive_datetimes() -> None:
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 10, 25, 12, 0))


def test_fixed_clock_only_moves_when_told_to() -> None:
    clock = FixedClock(datetime(2026, 10, 25, 12, 0, tzinfo=UTC))
    assert clock.now() == clock.now()
    clock.advance(timedelta(hours=2))
    assert clock.now() == datetime(2026, 10, 25, 14, 0, tzinfo=UTC)


def test_fixed_clock_converts_other_time_zones_to_utc() -> None:
    plus_three = timezone(timedelta(hours=3))
    clock = FixedClock(datetime(2026, 10, 25, 3, 0, tzinfo=plus_three))
    assert clock.now() == datetime(2026, 10, 25, 0, 0, tzinfo=UTC)
    assert clock.now().utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    ("utc_time", "expected_date"),
    [
        # Addis Ababa is UTC+3, so local midnight is 21:00 UTC.
        (datetime(2026, 10, 24, 20, 59, tzinfo=UTC), date(2026, 10, 24)),
        (datetime(2026, 10, 24, 21, 0, tzinfo=UTC), date(2026, 10, 25)),
        (datetime(2026, 10, 25, 5, 0, tzinfo=UTC), date(2026, 10, 25)),
    ],
)
def test_today_in_uses_the_group_time_zone(utc_time: datetime, expected_date: date) -> None:
    assert today_in(FixedClock(utc_time)) == expected_date


def test_today_in_accepts_another_time_zone() -> None:
    clock = FixedClock(datetime(2026, 10, 25, 3, 0, tzinfo=UTC))
    assert today_in(clock, "America/New_York") == date(2026, 10, 24)

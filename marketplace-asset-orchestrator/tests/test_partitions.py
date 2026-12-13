from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from marketplace_asset_orchestrator.engine.partitions import (
    UNPARTITIONED_KEY,
    AllPartitions,
    DailyPartitions,
    DaysOfMonth,
    DayWindow,
    Identity,
    MonthlyPartitions,
    MonthOfDay,
    Unpartitioned,
    parse_range,
)
from marketplace_asset_orchestrator.engine.planner import select_keys

START = date(2026, 10, 1)
DAYS = DailyPartitions(START).keys(date(2027, 2, 1))


def test_daily_partitions_are_complete_days_only():
    keys = DailyPartitions(START).keys(date(2026, 10, 4))
    assert keys == ["2026-10-01", "2026-10-02", "2026-10-03"]
    assert DailyPartitions(START).keys(START) == []


def test_monthly_partitions_include_the_month_in_progress():
    assert MonthlyPartitions(START).keys(date(2026, 11, 2)) == ["2026-10", "2026-11"]
    assert MonthlyPartitions(START).keys(date(2026, 11, 1)) == ["2026-10"]
    assert MonthlyPartitions(date(2026, 12, 1)).keys(date(2027, 1, 2)) == ["2026-12", "2027-01"]


def test_unpartitioned_has_one_key():
    assert Unpartitioned().keys(START) == [UNPARTITIONED_KEY]


@given(st.integers(0, len(DAYS) - 1), st.integers(0, 10), st.integers(0, 40))
def test_day_window_stays_inside_window_and_existing_keys(i, back, forward):
    day = DAYS[i]
    got = DayWindow(back, forward).upstream_keys(day, DAYS)
    d0 = date.fromisoformat(day)
    assert all(-back <= (date.fromisoformat(k) - d0).days <= forward for k in got)
    expected = sum(
        1
        for off in range(-back, forward + 1)
        if (d0 + timedelta(days=off)).isoformat() in set(DAYS)
    )
    assert len(got) == expected


@given(st.sampled_from(DAYS))
def test_month_of_day_and_days_of_month_are_inverse(day):
    months = MonthlyPartitions(START).keys(date(2027, 2, 1))
    (month,) = MonthOfDay().upstream_keys(day, months)
    assert day in DaysOfMonth().upstream_keys(month, DAYS)


def test_identity_and_all_mappings():
    assert Identity().upstream_keys("2026-10-02", DAYS) == ["2026-10-02"]
    assert Identity().upstream_keys("2030-01-01", DAYS) == []
    assert AllPartitions().upstream_keys(UNPARTITIONED_KEY, DAYS) == DAYS


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("2026-10-02..2026-10-03", ["2026-10-02", "2026-10-03"]),
        ("..2026-10-01", ["2026-10-01"]),
        ("2026-10-01,2026-10-05", ["2026-10-01", "2026-10-05"]),
        ("*", DAYS[:5]),
    ],
)
def test_parse_range(spec, expected):
    assert parse_range(spec, DAYS[:5]) == expected


def test_daily_range_selects_overlapping_months():
    months = ["2026-10", "2026-11", "2026-12"]
    assert select_keys(months, "2026-11-15..2026-12-02") == ["2026-11", "2026-12"]
    assert select_keys([UNPARTITIONED_KEY], "2026-11-15..") == [UNPARTITIONED_KEY]

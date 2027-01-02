from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from harvest.clean import Cleaned
from harvest.config import Config
from harvest.health import health
from harvest.quality import CHECKS, assess, price_shift, volume_drop

NOW = datetime(2026, 1, 2, 12, tzinfo=UTC)
CONFIG = Config(sources={})


@pytest.mark.parametrize(
    "now,before,expected",
    [
        (100, [], None),  # nothing to compare with
        (100, [100], 0),
        (150, [100], 0),  # growth is fine
        (50, [100], 0.5),
        (100, [100, 100, 9000], 0),  # one odd run does not move the baseline
    ],
)
def test_volume_drop(now, before, expected):
    assert volume_drop(now, before) == expected


def test_price_shift_ignores_a_few_changes_but_not_a_general_one():
    before = {str(i): 1000 for i in range(10)}
    assert price_shift(before | {"1": 10, "2": 99999}, before) == 0
    assert price_shift({k: v * 100 for k, v in before.items()}, before) == 99
    assert price_shift({k: v // 2 for k, v in before.items()}, before) == 0.5
    assert price_shift({"new": 5}, before) is None


@given(st.dictionaries(st.text(), st.integers(1, 10**6)))
def test_unchanged_prices_never_shift(prices):
    assert price_shift(prices, prices) in (0, None)


def test_checks_without_history_are_left_out():
    assert [c.name for c in assess(Cleaned(), CONFIG, complete=True)] == ["reject_rate"]


def test_incomplete_runs_are_not_judged_on_size():
    names = [c.name for c in assess(Cleaned(), CONFIG, complete=False, volumes=[100])]
    assert "volume_drop" not in names


def test_an_accepted_check_is_still_recorded_as_failed():
    [_, check] = assess(Cleaned(), CONFIG, True, volumes=[100], accept=["volume_drop"])
    assert (check.name, check.passed, check.accepted, check.blocks) == (
        "volume_drop", False, True, False,
    )  # fmt: skip
    assert check.name in CHECKS


@pytest.mark.parametrize(
    "age,last_run,state,healthy",
    [
        (1, ("succeeded", None), "ok", True),
        (1, ("partial", "1 pages"), "partial", True),
        (1, ("failed", "boom"), "failing", False),
        (27, ("succeeded", None), "stale", False),
        (None, ("failed", "boom"), "never loaded", False),
        (None, None, "never loaded", False),
    ],
)
def test_health(age, last_run, state, healthy):
    loaded = NOW - timedelta(hours=age) if age else None
    found = health("books", loaded, last_run, NOW, timedelta(hours=26))
    assert (found.state, found.healthy, found.age_hours) == (state, healthy, age)

from datetime import date

import pytest

from subscription_billing.money import format_gbp, prorate, round_half_up, vat_on, vat_rate_for
from subscription_billing.periods import add_months, interval_months, next_period_end


def test_prorate_rounds_half_up_to_the_penny():
    assert prorate(4900, 15, 31) == 2371  # 2370.97
    assert prorate(100, 1, 2) == 50
    assert prorate(5, 1, 2) == 3  # 2.5 rounds up, not to even
    assert prorate(4900, 31, 31) == 4900
    assert prorate(4900, 0, 31) == 0


@pytest.mark.parametrize("used, days", [(-1, 30), (31, 30), (0, 0)])
def test_prorate_rejects_impossible_periods(used, days):
    with pytest.raises(ValueError):
        prorate(1000, used, days)


def test_vat_is_twenty_percent_in_the_uk_and_zero_elsewhere():
    assert vat_rate_for("gb") == 2000
    assert vat_rate_for("DE") == 0
    assert vat_on(1029, 2000) == 206  # 205.8
    assert vat_on(4900, 0) == 0


def test_round_half_up_and_formatting():
    from decimal import Decimal

    assert round_half_up(Decimal("-2.5")) == -3
    assert format_gbp(123456) == "£1,234.56"
    assert format_gbp(-5) == "-£0.05"


def test_anchor_day_survives_short_months():
    jan31 = date(2026, 1, 31)
    feb = add_months(jan31, 1, 31)
    assert feb == date(2026, 2, 28)
    assert add_months(feb, 1, 31) == date(2026, 3, 31)  # anchor restores the 31st
    assert add_months(date(2027, 12, 29), 2, 29) == date(2028, 2, 29)  # leap year
    assert add_months(date(2026, 11, 15), 3, 15) == date(2027, 2, 15)  # crosses a year


def test_period_lengths_and_bad_input():
    assert next_period_end(date(2026, 3, 1), "month", 1) == date(2026, 4, 1)
    assert next_period_end(date(2026, 3, 1), "year", 1) == date(2027, 3, 1)
    assert interval_months("year") == 12
    with pytest.raises(ValueError):
        interval_months("week")
    with pytest.raises(ValueError):
        add_months(date(2026, 1, 1), 1, 32)

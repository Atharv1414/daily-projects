"""Forecast: Take-Two's Net Bookings for October-December 2026, against its own outlook.

Quarter = rest of Take-Two (no GTA VI) + GTA VI day one (from money.py) + GTA VI after day one.

After day one, copies sold are modelled week by week from 20 November to 31 December (six weeks):

* week 1 (20-26 Nov): copies beyond day one. Calibrated to Alinea Analytics' unconfirmed estimate of 53m copies
  after a week (grade C), with a wide range around it;
* each later week keeps a fixed share of the week before (weekly retention);
* the last two weeks (from 17 December) are lifted by Christmas buying.

Each copy earns Take-Two the base-case income per copy from the revenue split. GTA VI's online mode and add-on
spending are not included (online had not launched), which makes the forecast conservative.

This is a forecast to be checked: Take-Two reports the quarter in early February 2027.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from gta6_launch import money as M
from gta6_launch.assumptions import ASSUMPTIONS, scenario
from gta6_launch.facts import v

WEEKS = 6  # 20 Nov - 31 Dec
HOLIDAY_WEEKS = (4, 5)  # zero-based: 17-23 Dec and 24-31 Dec

# (low, base, high) for the forecast-only assumptions
FORECAST_ASSUMPTIONS = {
    "week1_units_m": (6.0, 10.3, 14.0),  # base: Alinea 53m after a week minus base-case day one (42.7m)
    "weekly_retention": (0.45, 0.55, 0.65),
    "holiday_lift": (1.2, 1.5, 1.8),
}
FORECAST_WHY = {
    "week1_units_m": "Copies sold 20-26 Nov. Base: Alinea Analytics' unconfirmed 53m after one week less the "
    "42.7m day-one estimate. Range +/- 40% because the source is grade C.",
    "weekly_retention": "Each week's sales as a share of the week before. Big launches typically halve within one to "
    "two weeks; Wikipedia attention for GTA VI halved every 3.3 days.",
    "holiday_lift": "Extra buying in the two weeks before and after Christmas, relative to the trend.",
}


@dataclass(frozen=True)
class QuarterForecast:
    weekly_units_m: list[float]
    tail_units_m: float
    day_one: float  # $m to Take-Two
    tail: float  # $m to Take-Two after day one
    gta6_quarter: float
    rest_of_take_two: float
    total: float
    vs_guide_high: float  # total / top of the outlook - 1


def weekly_units(week1: float, retention: float, lift: float) -> list[float]:
    trend = [week1 * retention**w for w in range(WEEKS)]
    return [u * (lift if w in HOLIDAY_WEEKS else 1.0) for w, u in enumerate(trend)]


def quarter(name: str = "base") -> QuarterForecast:
    i = {"low": 0, "base": 1, "high": 2}[name]
    f = {k: vals[i] for k, vals in FORECAST_ASSUMPTIONS.items()}
    p = scenario(name)
    s = M.split(p)
    weeks = weekly_units(f["week1_units_m"], f["weekly_retention"], f["holiday_lift"])
    tail_units = sum(weeks)
    tail = tail_units * s.take_two_per_unit
    rest = p["baseline_ex_gta6"]
    total = rest + s.take_two + tail
    return QuarterForecast(
        weekly_units_m=weeks,
        tail_units_m=tail_units,
        day_one=s.take_two,
        tail=tail,
        gta6_quarter=s.take_two + tail,
        rest_of_take_two=rest,
        total=total,
        vs_guide_high=total / v("q3_guide_high") - 1,
    )


def monte_carlo(n: int = 20_000, seed: int = 7) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)

    def tri(lo: float, mode: float, hi: float) -> np.ndarray:
        lo, hi = min(lo, hi), max(lo, hi)
        return rng.triangular(lo, mode, hi, n)

    draws = {k: tri(*vals) for k, vals in FORECAST_ASSUMPTIONS.items()}
    money = M.monte_carlo(n, seed=seed)
    per_unit = money["take_two"] / money["units"]
    base_a = ASSUMPTIONS["baseline_ex_gta6"]
    rest = tri(base_a.low, base_a.base, base_a.high)
    retention = draws["weekly_retention"]
    trend = sum(draws["week1_units_m"] * retention**w for w in range(WEEKS))
    holiday = sum(draws["week1_units_m"] * retention**w * (draws["holiday_lift"] - 1) for w in HOLIDAY_WEEKS)
    tail_units = trend + holiday
    total = rest + money["take_two"] + tail_units * per_unit
    return {"total": total, "gta6_quarter": money["take_two"] + tail_units * per_unit, "tail_units": tail_units}


def probability_above(x: np.ndarray, threshold: float) -> float:
    return float((x > threshold).mean())

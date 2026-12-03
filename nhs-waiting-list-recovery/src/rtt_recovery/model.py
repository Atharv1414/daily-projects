"""A week-by-week cohort model of England's waiting list, used to forecast 18-week performance and test options.

How it works
------------
The list is held as 105 cohorts: patients waiting 0-1 weeks, 1-2 weeks, ... 103-104 weeks, and over 104 weeks.
Each simulated week every cohort ages by one week and a fixed *volume* of patients leaves (clock stops plus other
removals); at month-end the month's new referrals that are still waiting join the youngest cohorts. Volume is the right lever because hospital capacity is a number of
appointments and operations, not a rate.

Who leaves is set by a *wait profile*: the chance of leaving in a given week, by how long someone has waited. It is
measured by following each wait band from one month-end to the next (patients waiting 12-14 weeks at the end of
one month should be waiting 16.3-18.3 weeks at the end of the next; the shortfall is the share who left), pooled over
the last six month-to-month steps.
Each week the exit volume is shared across cohorts in proportion to ``N[k] * leave_k``.

Options change the inputs: extra activity adds exit volume (spread like today, or aimed at patients about to pass 18
weeks, or at the longest waiters); demand management cuts new referrals; validation removes a share of pathways once.

The model is checked by back-testing: starting from a past month, given the actual referrals and exits, how close
does it get to the 18-week figure that was later published?
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from functools import cache

import numpy as np

from rtt_recovery import data as D

FOCUS = {
    "as_today": "Spread like today's activity",
    "about_to_breach": "Patients at 12-17 weeks, before they pass 18",
    "longest_first": "Patients waiting 40 weeks or more",
}
BREACH_BAND = (12, 18)
LONG_BAND = 40
VALIDATION_FROM = 12  # validation reviews pathways waiting at least this many weeks


def month_weeks(month: str) -> float:
    y, m = map(int, month.split("-"))
    return calendar.monthrange(y, m)[1] / 7


def next_month(month: str, n: int = 1) -> str:
    y, m = map(int, month.split("-"))
    m += n
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y}-{m:02d}"


def months_between(start: str, end: str) -> list[str]:
    """Months after start up to and including end."""
    out, m = [], start
    while m < end:
        m = next_month(m)
        out.append(m)
    return out


BANDS = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 22, 26, 30, 35, 40, 46, 52, 60, 70, 80, 92, 104]


def over(stock: np.ndarray, x: float) -> float:
    """Pathways waiting at least x weeks, treating each weekly bin as evenly spread."""
    k = int(np.floor(x))
    if k >= len(stock):
        return 0.0
    return float(stock[k] * (k + 1 - x) + stock[k + 1 :].sum())


def band_survival(a: np.ndarray, b: np.ndarray, gap: float) -> np.ndarray:
    """Share of each wait band at one month-end still waiting at the next (gap = weeks between the two)."""
    out = []
    for lo, hi in zip(BANDS, [*BANDS[1:], None], strict=True):
        before = over(a, lo) - (over(a, hi) if hi is not None else 0.0)
        after = over(b, lo + gap) - (over(b, hi + gap) if hi is not None else 0.0)
        out.append(after / before if before > 0 else 1.0)
    return np.array(out)


def wait_profile(window: list[str]) -> np.ndarray:
    """Weekly chance of leaving the list by weeks waited, measured by following each wait band from one month-end
    to the next over the months in `window` (pooled), so it does not assume the list is steady."""
    survive = []
    for m0, m1 in zip(window[:-1], window[1:], strict=True):
        survive.append(band_survival(D.bins(m0), D.bins(m1), month_weeks(m1)))
    gaps = [month_weeks(m) for m in window[1:]]
    weekly = 1 - np.mean([np.clip(s, 1e-6, 1) ** (1 / g) for s, g in zip(survive, gaps, strict=True)], axis=0)
    profile = np.empty(D.WEEKS)
    for i, lo in enumerate(BANDS):
        hi = BANDS[i + 1] if i + 1 < len(BANDS) else D.WEEKS
        profile[lo:hi] = weekly[i]
    return np.clip(profile, 0.001, 0.6)


@dataclass(frozen=True)
class Scenario:
    extra_activity: float = 0.0  # extra exits as a share of the baseline volume, e.g. 0.05 = 5% more
    focus: str = "as_today"
    demand_change: float = 0.0  # change in new referrals, e.g. -0.03 = 3% fewer
    validation: float = 0.0  # one-off share of pathways waiting 12+ weeks found not to need treatment
    label: str = "Baseline"

    def __post_init__(self):
        if self.focus not in FOCUS:
            raise ValueError(f"focus must be one of {sorted(FOCUS)}")


@dataclass
class Plan:
    """Monthly inputs for a run: referrals joining and patients leaving, per month."""

    months: list[str]
    inflow: list[float]
    exits: list[float]
    note: str = ""


@dataclass
class Result:
    months: list[str]
    pct_18: list[float]
    waiting: list[float]
    over_52: list[float]
    median: list[float]
    extra_per_month: float = 0.0
    stock: np.ndarray = field(default=None, repr=False)

    def at(self, month: str) -> dict:
        i = self.months.index(month)
        return {"pct_18": self.pct_18[i], "waiting": self.waiting[i], "over_52": self.over_52[i]}


def _weights(stock: np.ndarray, profile: np.ndarray, focus: str) -> np.ndarray:
    if focus == "as_today":
        w = stock * profile
    elif focus == "about_to_breach":
        w = np.zeros_like(stock)
        w[BREACH_BAND[0] : BREACH_BAND[1]] = stock[BREACH_BAND[0] : BREACH_BAND[1]]
    else:
        w = np.zeros_like(stock)
        w[LONG_BAND:] = stock[LONG_BAND:]
    total = w.sum()
    return w / total if total > 0 else w


def _take(stock: np.ndarray, weights: np.ndarray, volume: float) -> np.ndarray:
    """Remove `volume` patients spread by `weights`, never more than a cohort holds; spill any excess to the rest."""
    take = np.zeros_like(stock)
    left = volume
    w = weights.copy()
    for _ in range(4):
        if left <= 1e-9 or w.sum() <= 0:
            break
        want = left * w / w.sum()
        room = stock - take
        got = np.minimum(want, room)
        take += got
        left -= got.sum()
        w = np.where(room - got > 1e-9, w, 0.0)
    return take


def newcomer_share(window: list[str]) -> float:
    """Share of a month's new referrals still waiting at month-end. The rest start and finish inside the month
    (a quick appointment, a straight-to-test result), so they never appear in a month-end count."""
    n = D.national()
    shares = [(D.bins(m).sum() - over(D.bins(m), month_weeks(m))) / n.loc[m, "new_periods"] for m in window]
    return float(np.mean(shares))


def simulate(
    start: np.ndarray, plan: Plan, profile: np.ndarray, scenario: Scenario | None = None, stay: float = 1.0
) -> Result:
    """Run the plan month by month. `stay` is the newcomer share: only that part of new referrals joins the
    month-end list, and the activity spent on the rest is not available for patients already waiting."""
    s = scenario or Scenario()
    stock = start.astype(float).copy()
    if s.validation:
        reviewed = stock[VALIDATION_FROM:] * s.validation
        stock[VALIDATION_FROM:] -= reviewed
    out = Result([], [], [], [], [])
    base_total = sum(plan.exits)
    out.extra_per_month = s.extra_activity * base_total / len(plan.months) if plan.months else 0.0
    carry = 0.0
    for month, inflow, exits in zip(plan.months, plan.inflow, plan.exits, strict=True):
        weeks = month_weeks(month) + carry
        steps = int(round(weeks))
        carry = weeks - steps
        referrals = inflow * (1 + s.demand_change)
        # Patients already waiting: they leave at the month's activity volume, less what was spent on referrals
        # that started and finished inside the month.
        week_out = max(exits - referrals * (1 - stay), 0.0) / steps
        week_extra = exits * s.extra_activity / steps
        for _ in range(steps):
            stock -= _take(stock, _weights(stock, profile, "as_today"), week_out)
            if week_extra:
                stock -= _take(stock, _weights(stock, profile, s.focus), week_extra)
            aged = np.zeros_like(stock)
            aged[1:] = stock[:-1]
            aged[-1] += stock[-1]
            stock = aged
        # This month's referrals still waiting at month-end, spread evenly over the weeks of the month.
        stock[:steps] += referrals * stay / steps
        total = stock.sum()
        out.months.append(month)
        out.pct_18.append(stock[:18].sum() / total)
        out.waiting.append(total)
        out.over_52.append(stock[52:].sum())
        out.median.append(D.median_weeks(stock))
    out.stock = stock
    return out


# ---------------------------------------------------------------- forecast inputs


def actual_plan(months: list[str]) -> Plan:
    n = D.national()
    return Plan(
        months,
        [float(n.loc[m, "new_periods"]) for m in months],
        [float(n.loc[m, "stops"] + n.loc[m, "other_removals"]) for m in months],
        "actual referrals and exits",
    )


def growth(col: str) -> float:
    """Growth of the last 12 months over the 12 before (the same-month baseline is scaled by this)."""
    n = D.national()[col] if col != "exits" else D.national()["stops"] + D.national()["other_removals"]
    n = n.dropna()
    return float(n.iloc[-12:].sum() / n.iloc[-24:-12].sum())


@cache
def forecast_plan(end: str, start: str | None = None) -> Plan:
    """Baseline for future months: the same calendar month last year, scaled by the past year's growth."""
    start = start or D.latest()
    n = D.national()
    exits = n["stops"] + n["other_removals"]
    g_in, g_out = growth("new_periods"), growth("exits")
    months, inflow, out = months_between(start, end), [], []
    for m in months:
        k = 1
        while next_month(m, -12 * k) not in n.index:
            k += 1  # beyond a year ahead, step back further and compound the growth
        ref = next_month(m, -12 * k)
        inflow.append(float(n.loc[ref, "new_periods"]) * g_in**k)
        out.append(float(exits.loc[ref]) * g_out**k)
    return Plan(months, inflow, out, f"same month last year x growth (referrals {g_in:.3f}, exits {g_out:.3f})")


PROFILE_MONTHS = 7  # six month-to-month steps


def window_before(month: str) -> list[str]:
    ms = D.months()
    i = ms.index(month)
    return ms[max(0, i - PROFILE_MONTHS + 1) : i + 1]


@cache
def stay_before(month: str) -> float:
    return newcomer_share(window_before(month))


@cache
def profile_before(month: str) -> np.ndarray:
    ms = D.months()
    i = ms.index(month)
    return wait_profile(ms[max(0, i - PROFILE_MONTHS + 1) : i + 1])


def run(scenario: Scenario | None = None, end: str = "2027-03") -> Result:
    return _run(scenario or Scenario(), end)


@cache
def _run(scenario: Scenario, end: str) -> Result:
    start = D.latest()
    return simulate(D.bins(start), forecast_plan(end), profile_before(start), scenario, stay_before(start))


@cache
def required_activity(focus: str, target: float = 0.70, end: str = "2027-03", **kw) -> float:
    """Smallest extra activity (share of baseline exits) that reaches `target` by `end`, by bisection."""
    lo, hi = 0.0, 1.0
    if run(Scenario(extra_activity=hi, focus=focus, **kw), end).at(end)["pct_18"] < target:
        return float("inf")
    for _ in range(30):
        mid = (lo + hi) / 2
        if run(Scenario(extra_activity=mid, focus=focus, **kw), end).at(end)["pct_18"] >= target:
            hi = mid
        else:
            lo = mid
    return hi


@dataclass
class Backtest:
    start: str
    months: list[str]
    predicted: list[float]
    actual: list[float]

    @property
    def mae_pp(self) -> float:
        return float(np.mean(np.abs(np.array(self.predicted) - np.array(self.actual)))) * 100

    @property
    def end_error_pp(self) -> float:
        return (self.predicted[-1] - self.actual[-1]) * 100


def backtest(start: str, horizon: int = 6, volumes: str = "actual") -> Backtest:
    """Start from a past month and forecast forward, with actual volumes or with the baseline rule."""
    months = months_between(start, next_month(start, horizon))
    if volumes == "actual":
        plan = actual_plan(months)
    else:
        plan = _baseline_as_of(start, months)
    res = simulate(D.bins(start), plan, profile_before(start), stay=stay_before(start))
    actual = [float(D.national().loc[m, "pct_18"]) for m in months]
    return Backtest(start, months, res.pct_18, actual)


def _baseline_as_of(start: str, months: list[str]) -> Plan:
    """The forecast rule, using only data up to `start`."""
    n = D.national().loc[:start]
    exits = n["stops"] + n["other_removals"]
    g_in = n["new_periods"].iloc[-12:].sum() / n["new_periods"].iloc[-24:-12].sum() if len(n) >= 24 else 1.0
    e = exits.dropna()
    g_out = e.iloc[-12:].sum() / e.iloc[-24:-12].sum() if len(e) >= 24 else 1.0
    return Plan(
        months,
        [float(n.loc[next_month(m, -12), "new_periods"]) * g_in for m in months],
        [float(exits.loc[next_month(m, -12)]) * g_out for m in months],
    )

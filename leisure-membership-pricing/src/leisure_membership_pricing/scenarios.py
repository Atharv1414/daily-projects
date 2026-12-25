"""Twelve-month projection of members, income and gym crowding under each pricing option.

The starting point is each centre's own last twelve months: its churn, joiners and
tier changes at today's prices. A price change moves those rates by the elasticities
estimated from the pilot. Tiers the pilot did not test use the same elasticities, an
assumption the sensitivity analysis stresses.

"Members" always means everyone live at any point in the month, as in the panel and in
the visit rates. Month 1 is therefore today's active members plus that month's joiners,
and month 12 is the same calendar month as the turnstile extract, one year on.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import pandas as pd

from . import capacity
from . import config as c
from .config import PricingOption, _round_50p
from .pilot import PilotResult


@dataclass(frozen=True)
class Elasticities:
    churn: float  # relative change in churn per relative change in price
    joins: float  # relative change in joiners per relative change in price
    downgrade_per_gap: float  # extra monthly Standard -> Off-Peak rate per relative gap change
    other_tiers: float = 1.0  # multiplier on churn/joins elasticities for untested tiers

    @classmethod
    def from_pilot(cls, p: PilotResult) -> Elasticities:
        return cls(p.churn_elasticity.point, p.join_elasticity.point, p.downgrade_per_gap.point)


@dataclass(frozen=True)
class Baseline:
    stock: dict[tuple[str, str], float]  # members still active at the end of the last month
    churn: dict[tuple[str, str], float]  # monthly churn, last 12 months
    joiners: dict[tuple[str, str], float]  # joiners a month, last 12 months
    downgrade: dict[str, float]  # monthly Standard -> Off-Peak rate by centre
    prices: dict[tuple[str, str], float]  # price today


def baseline(spells: pd.DataFrame, panel: pd.DataFrame, prices: dict[tuple[str, str], float]) -> Baseline:
    last12 = panel[panel["month"] > pd.Period(c.LAST_MONTH, "M") - 12]
    g = last12.groupby(["centre", "tier"])[["members", "joiners", "leavers", "downgrades"]].sum()
    stock = spells[spells["status"] == "active"].groupby(["centre", "tier"]).size()
    keys = [(ce.name, t) for ce in c.CENTRES for t in c.TIERS]
    return Baseline(
        stock={k: float(stock.get(k, 0)) for k in keys},
        churn={k: float(g.loc[k, "leavers"] / g.loc[k, "members"]) for k in keys},
        joiners={k: float(g.loc[k, "joiners"] / 12) for k in keys},
        downgrade={
            ce.name: float(
                g.loc[(ce.name, "standard"), "downgrades"] / g.loc[(ce.name, "standard"), "members"]
            )
            for ce in c.CENTRES
        },
        prices=dict(prices),
    )


def option_prices(option: PricingOption, today: dict[tuple[str, str], float]) -> dict[tuple[str, str], float]:
    new = {}
    for (centre, tier), p in today.items():
        if (centre, tier) in option.centre_prices:
            new[(centre, tier)] = option.centre_prices[(centre, tier)]
        elif tier in option.prices:
            new[(centre, tier)] = option.prices[tier]
        elif option.pct_all and tier not in option.frozen:
            new[(centre, tier)] = _round_50p(p * (1 + option.pct_all))
        else:
            new[(centre, tier)] = p
    return new


@dataclass(frozen=True)
class Projection:
    option: PricingOption
    income: float  # membership income over the 12 months
    members_end: float  # month 12, as are the fields below
    end_stock: dict[tuple[str, str], float]
    concession_end: float
    peak_utilisation: float  # busiest weekday hour at the busiest centre, month 12
    busiest_centre: str
    hours_over_90: int  # weekday centre-hours above 90% of capacity, month 12


def project(
    option: PricingOption,
    base: Baseline,
    el: Elasticities,
    rates: pd.DataFrame,
    months: int = c.PROJECTION_MONTHS,
) -> Projection:
    new_prices = option_prices(option, base.prices)
    churn, joins = {}, {}
    for k, p0 in base.prices.items():
        rel = new_prices[k] / p0 - 1
        mult = 1.0 if k[1] == "standard" else el.other_tiers
        churn[k] = base.churn[k] * max(0.0, 1 + el.churn * mult * rel)
        joins[k] = base.joiners[k] * max(0.0, 1 + el.joins * mult * rel)
    down = {}
    for ce in c.CENTRES:
        s0, o0 = base.prices[(ce.name, "standard")], base.prices[(ce.name, "off_peak")]
        s1, o1 = new_prices[(ce.name, "standard")], new_prices[(ce.name, "off_peak")]
        gap_change = ((s1 - o1) - (s0 - o0)) / s0
        down[ce.name] = max(0.0, base.downgrade[ce.name] + el.downgrade_per_gap * gap_change)

    stock = {k: n + joins[k] for k, n in base.stock.items()}
    income = sum(new_prices[k] * n for k, n in stock.items())
    for _ in range(months - 1):
        nxt = {}
        for k, n in stock.items():
            nxt[k] = n * (1 - churn[k]) + joins[k]
        for ce in c.CENTRES:
            moved = stock[(ce.name, "standard")] * down[ce.name]
            nxt[(ce.name, "standard")] -= moved
            nxt[(ce.name, "off_peak")] += moved
        stock = nxt
        income += sum(new_prices[k] * n for k, n in stock.items())

    util = capacity.utilisation(rates, stock)
    peaks = capacity.peak_summary(util)
    return Projection(
        option=option,
        income=income,
        members_end=sum(stock.values()),
        end_stock=stock,
        concession_end=sum(n for (_, t), n in stock.items() if t == "concession"),
        peak_utilisation=float(peaks["peak_utilisation"].iloc[0]),
        busiest_centre=str(peaks["centre"].iloc[0]),
        hours_over_90=int(peaks["hours_over"].sum()),
    )


@dataclass(frozen=True)
class Appraisal:
    projection: Projection
    extra_income: float  # against holding prices
    concession_change: float  # relative to holding prices
    closes_gap: bool
    peak_ok: bool
    concessions_ok: bool

    @property
    def passes(self) -> bool:
        return not self.fails

    @property
    def fails(self) -> list[str]:
        """Names of the criteria this option misses."""
        checks = (("gap", self.closes_gap), ("crowding", self.peak_ok), ("concessions", self.concessions_ok))
        return [name for name, ok in checks if not ok]


def appraise(base: Baseline, el: Elasticities, rates: pd.DataFrame) -> list[Appraisal]:
    projections = [project(o, base, el, rates) for o in c.OPTIONS]
    hold = projections[0]
    out = []
    for p in projections:
        extra = p.income - hold.income
        conc = p.concession_end / hold.concession_end - 1
        out.append(
            Appraisal(
                projection=p,
                extra_income=extra,
                concession_change=conc,
                closes_gap=extra >= c.FUNDING_GAP,
                peak_ok=p.peak_utilisation <= c.MAX_PEAK_UTILISATION,
                concessions_ok=conc >= -c.MAX_CONCESSION_LOSS,
            )
        )
    return out


def recommend(appraisals: list[Appraisal]) -> Appraisal | None:
    """The option that meets every criterion with the most extra income, if any does."""
    passing = [a for a in appraisals if a.passes]
    return max(passing, key=lambda a: a.extra_income) if passing else None


def closest(appraisals: list[Appraisal]) -> Appraisal:
    """The option with the fewest missed criteria, then the most income. Not a recommendation:
    it is the one worth stress-testing when nothing passes."""
    return min(appraisals, key=lambda a: (len(a.fails), -a.extra_income))


def extra_income(option: PricingOption, base: Baseline, el: Elasticities, rates: pd.DataFrame) -> float:
    return project(option, base, el, rates).income - project(c.OPTIONS[0], base, el, rates).income


def _cases(el: Elasticities, pilot: PilotResult) -> dict[str, list[Elasticities]]:
    """Each assumption at both ends of its range, the others held."""
    return {
        "Churn response to price": [
            replace(el, churn=pilot.churn_elasticity.low),
            replace(el, churn=pilot.churn_elasticity.high),
        ],
        "Joiner response to price": [
            replace(el, joins=pilot.join_elasticity.low),
            replace(el, joins=pilot.join_elasticity.high),
        ],
        "Moves to Off-Peak": [
            replace(el, downgrade_per_gap=pilot.downgrade_per_gap.low),
            replace(el, downgrade_per_gap=pilot.downgrade_per_gap.high),
        ],
        "Untested tiers: half to double": [replace(el, other_tiers=0.5), replace(el, other_tiers=2.0)],
    }


def stress(option: PricingOption, base: Baseline, pilot: PilotResult, rates: pd.DataFrame) -> pd.DataFrame:
    """The option against every criterion with each assumption at each end of its range."""
    rows = []
    for name, ends in _cases(Elasticities.from_pilot(pilot), pilot).items():
        for el in ends:
            a = next(x for x in appraise(base, el, rates) if x.projection.option == option)
            rows.append(
                dict(
                    assumption=name,
                    extra_income=a.extra_income,
                    peak=a.projection.peak_utilisation,
                    concession_change=a.concession_change,
                    fails=", ".join(a.fails),
                )
            )
    return pd.DataFrame(rows).sort_values(["assumption", "extra_income"]).reset_index(drop=True)


def tornado(option: PricingOption, base: Baseline, pilot: PilotResult, rates: pd.DataFrame) -> pd.DataFrame:
    """Extra income when each assumption moves to the end of its range, the others held."""
    centre = extra_income(option, base, Elasticities.from_pilot(pilot), rates)
    rows = []
    for name, g in stress(option, base, pilot, rates).groupby("assumption"):
        lo, hi = g["extra_income"].min(), g["extra_income"].max()
        rows.append(dict(assumption=name, low=lo, high=hi, centre=centre))
    return pd.DataFrame(rows).assign(span=lambda d: d["high"] - d["low"]).sort_values("span")


def break_even_churn(option: PricingOption, base: Baseline, el: Elasticities, rates: pd.DataFrame) -> float:
    """Churn elasticity at which the option earns no more than holding prices (bisection)."""
    lo, hi = el.churn, el.churn + 40.0
    if extra_income(option, base, replace(el, churn=hi), rates) > 0:
        return float("inf")
    for _ in range(50):
        mid = (lo + hi) / 2
        if extra_income(option, base, replace(el, churn=mid), rates) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2

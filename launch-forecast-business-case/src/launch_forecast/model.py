"""Patient-based launch forecast and business case for a fictional add-on epilepsy therapy, HX-201.

The structure is the one pharma forecasting teams use: an epidemiology funnel gives the addressable
patients in each market; reimbursement timing says when each market opens; an S-curve says how quickly
the product reaches its peak share; price, persistence, loss of exclusivity and costs turn patients into a
P&L; and NPV, scenarios, a tornado and Monte Carlo say how much to trust the answer.

The Excel model in workbook.py implements the same arithmetic with live formulas; tests check they agree.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

YEARS = list(range(2027, 2037))  # launch January 2027, ten-year view
MARKETS = ("England", "Scotland", "Wales", "Northern Ireland", "Ireland")


@dataclass(frozen=True)
class Market:
    people_with_epilepsy: float
    access_month: float  # months after launch (Jan 2027) until reimbursed use starts
    currency: str = "GBP"


@dataclass(frozen=True)
class Inputs:
    # Epidemiology funnel (shares apply in this order).
    focal_share: float = 0.60  # share of people with epilepsy who have focal epilepsy
    treated_share: float = 0.85  # on anti-seizure medicines
    drug_resistant_share: float = 0.30  # seizures not controlled after two or more medicines
    eligible_share: float = 0.70  # not on a surgery pathway, suitable for an add-on
    # Uptake
    peak_share: float = 0.06  # of addressable patients at peak
    years_to_peak: float = 5.0  # from the date each market opens
    persistence: float = 0.75  # average share of a treated year that is actually paid for
    # Price
    annual_cost_gbp: float = 2600.0  # net annual cost of treatment, UK
    annual_cost_eur: float = 3100.0  # net annual cost of treatment, Ireland
    gbp_per_eur: float = 0.85
    loe_year: int = 2035  # loss of exclusivity
    loe_price_drop: float = 0.70  # cost per patient falls this much once generics arrive
    # Costs (£). Sized for a UK & Ireland affiliate that shares an existing neurology team.
    cogs_share: float = 0.08
    launch_costs: tuple[float, ...] = (1_800_000, 1_000_000, 400_000)  # extra launch marketing, years 1-3
    field_force: float = 900_000  # allocated share of the neurology field team a year, until loss of exclusivity
    medical_affairs: float = 450_000  # a year
    marketing_share: float = 0.08  # ongoing marketing as a share of revenue
    pre_launch_investment: float = 2_500_000  # 2026: market access dossiers, advisory boards, launch readiness
    discount_rate: float = 0.08
    # Markets
    markets: dict[str, Market] = field(
        default_factory=lambda: {
            "England": Market(510_000, 6),
            "Scotland": Market(49_000, 9),
            "Wales": Market(28_000, 9),
            "Northern Ireland": Market(17_000, 9),
            "Ireland": Market(45_000, 18, "EUR"),
        }
    )


def with_access_delay(inp: Inputs, months: float) -> Inputs:
    """Shift every market's access date by `months` (used for scenarios and the tornado)."""
    return replace(
        inp, markets={k: replace(m, access_month=max(0.0, m.access_month + months)) for k, m in inp.markets.items()}
    )


SCENARIOS: dict[str, Inputs] = {
    "Low": with_access_delay(
        replace(
            Inputs(), peak_share=0.035, years_to_peak=6, persistence=0.65, annual_cost_gbp=2300, annual_cost_eur=2750
        ),
        6,
    ),
    "Base": Inputs(),
    "High": with_access_delay(
        replace(
            Inputs(), peak_share=0.09, years_to_peak=4, persistence=0.80, annual_cost_gbp=2800, annual_cost_eur=3300
        ),
        -3,
    ),
}


def uptake(years_since_access: float, years_to_peak: float) -> float:
    """S-curve (smoothstep) from 0 at access to 1 at peak. Simple enough to write as an Excel formula."""
    x = min(1.0, max(0.0, years_since_access) / years_to_peak)
    return x * x * (3 - 2 * x)


def addressable(inp: Inputs, people: float) -> float:
    return people * inp.focal_share * inp.treated_share * inp.drug_resistant_share * inp.eligible_share


@dataclass(frozen=True)
class Forecast:
    patients: dict[str, list[float]]  # market -> patients on treatment (average over the year)
    revenue: dict[str, list[float]]  # market -> £
    pnl: dict[str, list[float]]  # line -> £ by year
    npv: float
    peak_revenue: float
    peak_year: int
    payback_year: int | None


def forecast(inp: Inputs) -> Forecast:
    patients: dict[str, list[float]] = {}
    revenue: dict[str, list[float]] = {}
    for name, m in inp.markets.items():
        addr = addressable(inp, m.people_with_epilepsy)
        cost = inp.annual_cost_eur * inp.gbp_per_eur if m.currency == "EUR" else inp.annual_cost_gbp
        p_row, r_row = [], []
        for i, year in enumerate(YEARS):
            # Average of uptake at the start and end of the year, so a market that opens mid-year
            # contributes in that year.
            start = (i * 12 - m.access_month) / 12
            end = (i * 12 + 12 - m.access_month) / 12
            avg = (uptake(start, inp.years_to_peak) + uptake(end, inp.years_to_peak)) / 2
            pts = addr * inp.peak_share * avg
            price = cost * (1 - inp.loe_price_drop) if year >= inp.loe_year else cost
            p_row.append(pts)
            r_row.append(pts * price * inp.persistence)
        patients[name], revenue[name] = p_row, r_row

    total = [sum(revenue[m][i] for m in revenue) for i in range(len(YEARS))]
    launch = [inp.launch_costs[i] if i < len(inp.launch_costs) else 0.0 for i in range(len(YEARS))]
    field_force = [inp.field_force if y < inp.loe_year else 0.0 for y in YEARS]
    pnl = {
        "Revenue": total,
        "Cost of goods": [-r * inp.cogs_share for r in total],
        "Launch marketing": [-x for x in launch],
        "Ongoing marketing": [-r * inp.marketing_share for r in total],
        "Field force": [-x for x in field_force],
        "Medical affairs": [-inp.medical_affairs for _ in YEARS],
    }
    pnl["Net cash flow"] = [sum(pnl[k][i] for k in pnl) for i in range(len(YEARS))]
    flows = pnl["Net cash flow"]
    # Year 0 (2026) investment undiscounted; 2027 discounted one year, as Excel's NPV() does.
    npv = -inp.pre_launch_investment + sum(f / (1 + inp.discount_rate) ** (i + 1) for i, f in enumerate(flows))
    cum, payback = -inp.pre_launch_investment, None
    for year, f in zip(YEARS, flows, strict=True):
        cum += f
        if cum >= 0 and payback is None:
            payback = year
    peak_i = int(np.argmax(total))
    return Forecast(patients, revenue, pnl, npv, total[peak_i], YEARS[peak_i], payback)


# ------------------------------------------------------------------------------------- sensitivity

TORNADO: dict[str, tuple[str, float, float]] = {
    # label: (what to change, low value, high value)
    "Peak share of addressable patients": ("peak_share", 0.035, 0.09),
    "Annual cost of treatment (UK)": ("annual_cost_gbp", 2200.0, 3000.0),
    "Persistence": ("persistence", 0.60, 0.85),
    "Drug-resistant share": ("drug_resistant_share", 0.25, 0.35),
    "Years to peak": ("years_to_peak", 7.0, 3.5),
    "Reimbursement delay (all markets, months)": ("delay", 12.0, -3.0),
    "Discount rate": ("discount_rate", 0.10, 0.06),
}


def _apply(inp: Inputs, key: str, value: float) -> Inputs:
    if key == "delay":
        return with_access_delay(inp, value)
    return replace(inp, **{key: value})


def tornado(base: Inputs | None = None) -> list[tuple[str, float, float]]:
    """(label, NPV at the low value, NPV at the high value), widest swing first."""
    base = base or Inputs()
    rows = []
    for label, (key, lo, hi) in TORNADO.items():
        rows.append((label, forecast(_apply(base, key, lo)).npv, forecast(_apply(base, key, hi)).npv))
    return sorted(rows, key=lambda r: -abs(r[2] - r[1]))


def monte_carlo(n: int = 5000, seed: int = 11, base: Inputs | None = None) -> np.ndarray:
    """NPV for n draws. Triangular distributions (low, most likely, high) on the uncertain inputs."""
    base = base or Inputs()
    rng = np.random.default_rng(seed)
    draws = {
        "peak_share": rng.triangular(0.03, 0.06, 0.10, n),
        "annual_cost_gbp": rng.triangular(2200, 2600, 2900, n),
        "persistence": rng.triangular(0.60, 0.75, 0.85, n),
        "drug_resistant_share": rng.triangular(0.25, 0.30, 0.36, n),
        "years_to_peak": rng.triangular(3.5, 5.0, 7.0, n),
        "delay": rng.triangular(-3, 0, 12, n),
    }
    out = np.empty(n)
    for i in range(n):
        inp = replace(
            base,
            peak_share=draws["peak_share"][i],
            annual_cost_gbp=draws["annual_cost_gbp"][i],
            annual_cost_eur=draws["annual_cost_gbp"][i] / 2600 * base.annual_cost_eur,
            persistence=draws["persistence"][i],
            drug_resistant_share=draws["drug_resistant_share"][i],
            years_to_peak=draws["years_to_peak"][i],
        )
        out[i] = forecast(with_access_delay(inp, draws["delay"][i])).npv
    return out


def break_even_peak_share(base: Inputs | None = None) -> float:
    """The peak share at which NPV is exactly zero (bisection): the minimum the launch must achieve."""
    base = base or Inputs()
    lo, hi = 0.0, 0.5
    for _ in range(60):
        mid = (lo + hi) / 2
        if forecast(replace(base, peak_share=mid)).npv < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def irr(flows: list[float]) -> float | None:
    """Internal rate of return by bisection; None if the flows never change sign."""

    def npv(r: float) -> float:
        return sum(f / (1 + r) ** i for i, f in enumerate(flows))

    lo, hi = -0.99, 10.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2 if not math.isnan(lo) else None

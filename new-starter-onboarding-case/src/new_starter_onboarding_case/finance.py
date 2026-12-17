"""From simulated process changes to pounds: benefits per hire, the five-year cash flows,
NPV, IRR, payback, a tornado sensitivity, scenarios and a Monte Carlo."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from .config import ROLES, Finance
from .outcomes import withdrawal_probability
from .simulation import CaseResult


@dataclass(frozen=True)
class PerHire:
    """What changes for an average hire between the current and future designs."""

    withdrawals_avoided: float  # probability points per offer
    leavers_avoided: float  # per offer that starts
    replace_cost: float  # average cost of replacing a 90-day leaver, £
    billable_days_recovered: float
    admin_minutes_saved: float
    current: dict
    future: dict


def _expected(results: list[CaseResult], w_model, a_model, regions: pd.Series, rng) -> dict:
    df = pd.DataFrame(
        {
            "role": [r.role for r in results],
            "wait": [r.days_to_start for r in results],
            "not_ready": [0 if r.ready else 1 for r in results],
        }
    )
    df["weeks_waiting"] = df["wait"] / 7
    df["region"] = rng.choice(regions.index, size=len(df), p=regions.values)
    withdraw = np.concatenate(
        [
            withdrawal_probability(w_model, g["wait"].to_numpy(), role)
            for role, g in df.groupby("role")
        ]
    )
    order = np.concatenate([g.index.to_numpy() for _, g in df.groupby("role")])
    df.loc[order, "p_withdraw"] = withdraw
    df["p_leave"] = a_model.predict(df)
    billable = df["role"].map(lambda r: ROLES[r]["billable"])
    df["replace_cost"] = df["role"].map(lambda r: ROLES[r]["replace_cost"])
    return {
        "withdraw": float(df["p_withdraw"].mean()),
        "leave": float(df["p_leave"].mean()),
        "not_ready_billable": float((df["not_ready"] * billable).mean()),
        "replace_cost": float((df["p_leave"] * df["replace_cost"]).sum() / df["p_leave"].sum()),
        "admin_minutes": float(np.mean([r.admin_minutes for r in results])),
    }


def per_hire(
    current: list[CaseResult],
    future: list[CaseResult],
    w_model,
    a_model,
    cases: pd.DataFrame,
    days_lost_per_unready: float,
    seed: int = 5,
) -> PerHire:
    regions = cases["region"].value_counts(normalize=True)
    rng = np.random.default_rng(seed)
    now = _expected(current, w_model, a_model, regions, rng)
    then = _expected(future, w_model, a_model, regions, rng)
    return PerHire(
        withdrawals_avoided=now["withdraw"] - then["withdraw"],
        leavers_avoided=now["leave"] - then["leave"],
        replace_cost=now["replace_cost"],
        billable_days_recovered=(now["not_ready_billable"] - then["not_ready_billable"])
        * days_lost_per_unready,
        admin_minutes_saved=now["admin_minutes"] - then["admin_minutes"],
        current=now,
        future=then,
    )


def annual_benefit(p: PerHire, f: Finance, replace_multiplier: float = 1.0) -> dict[str, float]:
    starters = f.hires_per_year * (1 - p.future["withdraw"])
    parts = {
        "Fewer candidates withdrawing": p.withdrawals_avoided * f.hires_per_year * f.rerecruit_cost,
        "Fewer 90-day leavers": p.leavers_avoided * starters * p.replace_cost * replace_multiplier,
        "Billable days recovered": p.billable_days_recovered
        * f.hires_per_year
        * f.billable_day_value,
        "HR admin time released": p.admin_minutes_saved
        / 60
        * f.hires_per_year
        * f.hr_admin_hour_cost,
    }
    return {k: v * f.benefit_realisation for k, v in parts.items()}


def cash_flows(p: PerHire, f: Finance, replace_multiplier: float = 1.0) -> pd.DataFrame:
    benefit = sum(annual_benefit(p, f, replace_multiplier).values())
    rows = [
        {
            "year": 0,
            "benefit": 0.0,
            "cost": f.implementation + f.change_and_training + f.internal_team,
        }
    ]
    for year in range(1, f.years + 1):
        ramp = f.ramp[min(year - 1, len(f.ramp) - 1)]
        running = f.licence_per_year + f.support_per_year + f.idvt_per_check * f.hires_per_year
        rows.append({"year": year, "benefit": benefit * ramp, "cost": running})
    df = pd.DataFrame(rows)
    df["net"] = df["benefit"] - df["cost"]
    df["discounted"] = df["net"] / (1 + f.discount_rate) ** df["year"]
    df["cumulative"] = df["net"].cumsum()
    return df


def npv(flows: pd.DataFrame) -> float:
    return float(flows["discounted"].sum())


def irr(flows: pd.DataFrame) -> float | None:
    net = flows["net"].to_numpy()

    def f(r: float) -> float:
        return float(sum(v / (1 + r) ** t for t, v in enumerate(net)))

    if f(-0.99) * f(10.0) > 0:
        return None
    return float(brentq(f, -0.99, 10.0))


def payback_months(flows: pd.DataFrame) -> float | None:
    """Months until cumulative undiscounted cash turns positive, interpolating in the year."""
    cum = flows["cumulative"].to_numpy()
    net = flows["net"].to_numpy()
    for year in range(1, len(cum)):
        if cum[year] >= 0:
            fraction = -cum[year - 1] / net[year] if net[year] else 0
            return float((year - 1 + fraction) * 12)
    return None


DRIVERS = {
    "Benefit realisation": "benefit_realisation",
    "Cost to re-recruit a withdrawal": "rerecruit_cost",
    "Value of a billable day": "billable_day_value",
    "Hires per year": "hires_per_year",
    "Implementation cost": "implementation",
    "Licence per year": "licence_per_year",
    "HR admin hourly cost": "hr_admin_hour_cost",
}


def tornado(p: PerHire, f: Finance, swing: float = 0.25) -> pd.DataFrame:
    base = npv(cash_flows(p, f))
    rows = []
    for label, attr in DRIVERS.items():
        v = getattr(f, attr)
        lo_val = type(v)(v * (1 - swing)) if isinstance(v, int) else v * (1 - swing)
        hi_val = type(v)(v * (1 + swing)) if isinstance(v, int) else v * (1 + swing)
        lo = npv(cash_flows(p, replace(f, **{attr: lo_val})))
        hi = npv(cash_flows(p, replace(f, **{attr: hi_val})))
        rows.append({"driver": label, "low": lo - base, "high": hi - base})
    for label, mult in [("Cost of replacing a leaver", None)]:
        lo = npv(cash_flows(p, f, 1 - swing))
        hi = npv(cash_flows(p, f, 1 + swing))
        rows.append({"driver": label, "low": lo - base, "high": hi - base})
        del mult
    df = pd.DataFrame(rows)
    df["range"] = (df["high"] - df["low"]).abs()
    return df.sort_values("range", ascending=False).reset_index(drop=True)


SCENARIOS = {
    "Pessimistic": {
        "benefit_realisation": 0.6,
        "ramp": (0.3, 0.6, 0.8, 0.8, 0.8),
        "implementation": 145_000.0 * 1.3,
    },
    "Base": {},
    "Optimistic": {
        "benefit_realisation": 1.0,
        "ramp": (0.7, 1.0, 1.0, 1.0, 1.0),
        "hires_per_year": 1_900,
    },
}


def scenarios(p: PerHire, f: Finance) -> pd.DataFrame:
    rows = []
    for name, change in SCENARIOS.items():
        flows = cash_flows(p, replace(f, **change))
        rows.append(
            {
                "scenario": name,
                "npv": npv(flows),
                "irr": irr(flows),
                "payback_months": payback_months(flows),
            }
        )
    return pd.DataFrame(rows)


def monte_carlo(p: PerHire, f: Finance, draws: int = 5_000, seed: int = 3) -> np.ndarray:
    """NPVs with the uncertain inputs drawn from triangular ranges around the base case."""
    rng = np.random.default_rng(seed)
    out = np.empty(draws)
    for i in range(draws):
        g = replace(
            f,
            benefit_realisation=rng.triangular(0.45, 0.85, 1.0),
            rerecruit_cost=rng.triangular(700, f.rerecruit_cost, 1_800),
            billable_day_value=rng.triangular(110, f.billable_day_value, 210),
            hires_per_year=int(rng.triangular(1_300, f.hires_per_year, 2_000)),
            implementation=rng.triangular(120_000, f.implementation, 230_000),
        )
        out[i] = npv(cash_flows(p, g, rng.triangular(0.6, 1.0, 1.3)))
    return out

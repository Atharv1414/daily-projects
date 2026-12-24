"""From fewer contacts to money, for each option.

Contacts avoided aren't savings until somebody leaves and isn't replaced. So a drop in workload
goes through the staffing model, and the saving in any year can't exceed the advisers who would
have left by then.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from . import config as c
from .demand import PilotResult
from .staffing import StaffingCurve


@dataclass(frozen=True)
class Baseline:
    """Today, as measured."""

    causes: pd.DataFrame  # from demand.by_cause
    curve: StaffingCurve
    pilot: PilotResult

    @property
    def staff(self) -> float:
        return float(self.curve(1.0))


@dataclass(frozen=True)
class Effects:
    """What an option does, each a number or an array of draws."""

    prevented: dict[str, float | np.ndarray]
    repeats: float | np.ndarray = 1.0  # multiplies the chance of a problem coming back
    minutes: float | np.ndarray = 1.0  # multiplies handling time


def likely_effects(option: c.Option, base: Baseline, strength: float = 1.0) -> Effects:
    """Best estimates. `strength` scales every effect, for sensitivity and break-even."""
    prevented = {k: min(1.0, r.mean * strength) for k, r in option.prevented.items()}
    if not option.ownership:
        return Effects(prevented)
    return Effects(
        prevented, 1 - (1 - base.pilot.ratio) * strength, 1 + (base.pilot.time_ratio - 1)
    )


def outcome(base: Baseline, effects: Effects, ramp: float) -> tuple:
    """(workload, long-running problems) as shares of today's, at `ramp` of the full effect."""
    repeats = 1 - (1 - np.asarray(effects.repeats)) * ramp
    minutes = 1 + (np.asarray(effects.minutes) - 1) * ramp
    work = long = 0.0
    for cause, row in base.causes.iterrows():
        problems = 1 - np.asarray(effects.prevented.get(cause, 0.0)) * ramp
        q = row["return_rate"]
        per_problem = (1 - q) / (1 - q * repeats)  # relative to today
        work = work + row["minutes"] * problems * per_problem * minutes
        long = long + row["long"] * problems * repeats**3  # three returns make four contacts
    return work / base.causes["minutes"].sum(), long / base.causes["long"].sum()


@dataclass(frozen=True)
class Case:
    flows: np.ndarray  # year 0 first
    staff_released: np.ndarray  # by year
    workload: np.ndarray

    @property
    def npv(self) -> float | np.ndarray:
        return npv(self.flows)


def npv(flows: np.ndarray, rate: float = c.DISCOUNT_RATE) -> float | np.ndarray:
    return (flows.T @ (1 + rate) ** -np.arange(flows.shape[0])).T


def irr(flows: np.ndarray) -> float | None:
    """None when there is no rate at which the flows break even."""
    if npv(flows, -0.99) * npv(flows, 10.0) > 0:
        return None
    return float(brentq(lambda r: npv(flows, r), -0.99, 10.0))


def payback_months(flows: np.ndarray) -> float | None:
    total = flows[0]
    for year, flow in enumerate(flows[1:], start=1):
        if total + flow >= 0 and flow > 0:
            return 12 * (year - 1 + max(0.0, -total) / flow)
        total += flow
    return None


def cash_flows(
    option: c.Option,
    base: Baseline,
    effects: Effects,
    setup: float | np.ndarray = 1.0,
    realised: float | np.ndarray = 1.0,
    agent_cost: float = c.AGENT_COST,
    attrition: float = c.ATTRITION,
) -> Case:
    long_cost = base.causes["long"].sum() * c.OMBUDSMAN_RATE * c.OMBUDSMAN_COST
    flows = [-option.setup * np.asarray(setup)]
    released, loads = [], []
    for year, ramp in enumerate(option.ramp, start=1):
        load, long = outcome(base, effects, ramp)
        # Averaged over the year, because people leave throughout it.
        can_leave = base.staff * (1 - (1 - attrition) ** (year - 0.5))
        freed = np.minimum((base.staff - base.curve(load)) * realised, can_leave)
        growth = (1 + c.WAGE_GROWTH) ** (year - 1)
        avoided = long_cost * (1 - long) * realised
        flows.append(freed * agent_cost * growth + avoided - option.yearly * growth)
        released.append(freed)
        loads.append(load)
    return Case(
        np.array(np.broadcast_arrays(*flows)),
        np.array(np.broadcast_arrays(*released)),
        np.array(np.broadcast_arrays(*loads)),
    )


def appraise(base: Baseline) -> pd.DataFrame:
    """One row per option on best estimates."""
    rows = []
    for option in c.OPTIONS:
        case = cash_flows(option, base, likely_effects(option, base))
        rows.append(
            {
                "option": option.id,
                "name": option.name,
                "workload_cut": 1 - case.workload[-1],
                "staff_released": case.staff_released[-1],
                "setup": option.setup,
                "npv": case.npv,
                "irr": irr(case.flows),
                "payback": payback_months(case.flows),
            }
        )
    return pd.DataFrame(rows).set_index("option")


def spreadsheet_npv(option: c.Option, base: Baseline) -> float:
    """The usual shortcut: minutes saved times cost per minute, in full, from day one."""
    load, _ = outcome(base, likely_effects(option, base), 1.0)
    saving = (1 - load) * base.staff * c.AGENT_COST
    growth = (1 + c.WAGE_GROWTH) ** np.arange(c.YEARS)
    return float(npv(np.concatenate([[-option.setup], (saving - option.yearly) * growth])))


@dataclass(frozen=True)
class MonteCarlo:
    npvs: pd.DataFrame  # a column per option, a row per draw

    @property
    def table(self) -> pd.DataFrame:
        best = self.npvs.where(self.npvs > 0, 0).idxmax(axis=1)
        nothing = (self.npvs <= 0).all(axis=1)
        return pd.DataFrame(
            {
                "p5": self.npvs.quantile(0.05),
                "p50": self.npvs.quantile(0.5),
                "p95": self.npvs.quantile(0.95),
                "pays": (self.npvs > 0).mean(),
                "best": [((best == name) & ~nothing).mean() for name in self.npvs],
            }
        )

    def beats(self, a: str, b: str) -> float:
        """How often a is worth more than b, in the same world."""
        return float((self.npvs[a] > self.npvs[b]).mean())


def monte_carlo(base: Baseline, draws: int = 10_000, seed: int = c.SEED) -> MonteCarlo:
    """Every option is judged in the same drawn world, so differences between them are fair."""
    rng = np.random.default_rng(seed)
    ranges: dict[tuple[int, str], np.ndarray] = {}

    def draw(r: c.Range) -> np.ndarray:
        return rng.triangular(r.low, r.likely, r.high, draws)

    p = base.pilot
    spread = (np.log(p.high) - np.log(p.low)) / 3.92
    # The pilot had willing teams and close attention. Rolled out, some of the effect fades.
    fades = rng.triangular(0.5, 0.85, 1.0, draws)
    repeats = 1 - (1 - np.exp(rng.normal(np.log(p.ratio), spread, draws))) * fades
    time_spread = (np.log(p.time_high) - np.log(p.time_low)) / 3.92
    minutes = np.exp(rng.normal(np.log(p.time_ratio), time_spread, draws))
    setup = rng.triangular(0.9, 1.1, 1.7, draws)
    realised = rng.triangular(0.6, 0.9, 1.0, draws)

    npvs = {}
    for option in c.OPTIONS:
        prevented = {}
        for cause, r in option.prevented.items():
            # B and D fix the same causes, so they must share the same draw.
            key = (id(option.prevented), cause)
            if key not in ranges:
                ranges[key] = draw(r)
            prevented[cause] = ranges[key]
        effects = Effects(
            prevented,
            repeats if option.ownership else 1.0,
            minutes if option.ownership else 1.0,
        )
        npvs[option.id] = cash_flows(option, base, effects, setup, realised).npv
    return MonteCarlo(pd.DataFrame(npvs))


def tornado(option: c.Option, base: Baseline) -> pd.DataFrame:
    """NPV with one assumption moved at a time, widest first."""

    def value(strength: float = 1.0, **changes) -> float:
        effects = likely_effects(option, base, strength)
        return float(cash_flows(option, base, effects, **changes).npv)

    rows = [
        ("Effect on contacts, 60% to 120%", value(0.6), value(1.2)),
        ("Savings actually taken, 60% to 100%", value(realised=0.6), value()),
        (
            "Cost of an adviser, -10% to +10%",
            value(agent_cost=c.AGENT_COST * 0.9),
            value(agent_cost=c.AGENT_COST * 1.1),
        ),
        ("Set-up cost, +50% to -10%", value(setup=1.5), value(setup=0.9)),
        ("Advisers leaving, 15% to 35% a year", value(attrition=0.15), value(attrition=0.35)),
    ]
    table = pd.DataFrame(rows, columns=["assumption", "low", "high"]).set_index("assumption")
    order = (table["high"] - table["low"]).abs().sort_values(ascending=False).index
    return table.loc[order]


def break_even_strength(option: c.Option, base: Baseline) -> float | None:
    """The share of the expected effect at which the option is worth nothing. None if never."""

    def value(strength: float) -> float:
        return float(cash_flows(option, base, likely_effects(option, base, strength)).npv)

    if value(0.0) > 0 or value(1.3) < 0:
        return None
    return float(brentq(value, 0.0, 1.3, xtol=1e-4))

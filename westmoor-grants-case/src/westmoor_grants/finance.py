"""The money case: four options, five years, Green Book discounting.

Charity trustees are not impressed by "the model has an AUC of 0.71". They want to
know what it costs, what it brings in, when it pays back, and what happens if the
optimistic assumptions are wrong. This module answers that, and makes the
assumptions arguable by keeping each one in a named field.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

# HM Treasury Green Book: 3.5% real, for appraisal periods up to 30 years.
DISCOUNT_RATE = 0.035


@dataclass(frozen=True)
class Assumptions:
    """Every number the case rests on, in one place, with a note on where it came from."""

    officer_day_cost: float = 215.0  # salary + on-costs / working days, 2026 figures
    annual_restricted_income: float = 1_820_000.0
    recovery_rate_uplift: float = 0.0  # share of eligible costs newly claimed
    officer_days_saved: float = 0.0
    redeployment_rate: float = 0.5  # saved days actually turned into other bids
    # Deliberately below the average award per officer day: the bids a freed-up day
    # goes to are the ones that were not being written, not the best in the pipeline.
    award_per_redeployed_day: float = 850.0
    build_cost: float = 0.0  # one-off, year 0
    annual_cost: float = 0.0  # licences, hosting, training
    adoption: tuple[float, ...] = (0.5, 0.9, 1.0, 1.0, 1.0)  # ramp-up by year
    years: int = 5


@dataclass(frozen=True)
class Option:
    name: str
    description: str
    assumptions: Assumptions


@dataclass(frozen=True)
class Appraisal:
    option: str
    cash_flows: tuple[float, ...]
    npv: float
    irr: float | None
    payback_years: float | None
    benefit_cost_ratio: float
    annual_benefit_steady_state: float
    notes: tuple[str, ...] = field(default_factory=tuple)


def annual_benefit(assumptions: Assumptions) -> float:
    """Benefit in a full year, once the thing is embedded.

    Two streams, deliberately kept apart because they are believed to different
    degrees: money recovered from grants that would otherwise be handed back, and
    officer time released from bids that were never going to land.
    """
    recovered = assumptions.annual_restricted_income * assumptions.recovery_rate_uplift
    released_days = assumptions.officer_days_saved * assumptions.redeployment_rate
    redeployed = released_days * assumptions.award_per_redeployed_day
    return round(recovered + redeployed, 2)


def cash_flows(assumptions: Assumptions) -> tuple[float, ...]:
    """Year 0 is the build; years 1 to n are benefit less running cost."""
    flows = [-assumptions.build_cost]
    steady = annual_benefit(assumptions)
    for year in range(assumptions.years):
        share = assumptions.adoption[min(year, len(assumptions.adoption) - 1)]
        flows.append(round(steady * share - assumptions.annual_cost, 2))
    return tuple(flows)


def npv(flows: tuple[float, ...], rate: float = DISCOUNT_RATE) -> float:
    return round(sum(value / (1 + rate) ** year for year, value in enumerate(flows)), 2)


def irr(flows: tuple[float, ...]) -> float | None:
    """Internal rate of return by bisection. None when the sign never changes, which
    is the honest answer for an option that never pays for itself."""
    if all(value >= 0 for value in flows) or all(value <= 0 for value in flows):
        return None
    low, high = -0.95, 10.0
    if npv(flows, low) * npv(flows, high) > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        if npv(flows, low) * npv(flows, mid) <= 0:
            high = mid
        else:
            low = mid
    return round((low + high) / 2, 4)


def payback(flows: tuple[float, ...], rate: float = DISCOUNT_RATE) -> float | None:
    """Discounted payback, interpolated within the year it happens."""
    cumulative = 0.0
    for year, value in enumerate(flows):
        discounted = value / (1 + rate) ** year
        if cumulative + discounted >= 0 and year > 0 and cumulative < 0:
            share = -cumulative / discounted
            return round(year - 1 + share, 2)
        cumulative += discounted
    return None


def appraise(option: Option) -> Appraisal:
    flows = cash_flows(option.assumptions)
    benefits = sum(
        value / (1 + DISCOUNT_RATE) ** year for year, value in enumerate(flows) if value > 0
    )
    costs = -sum(
        value / (1 + DISCOUNT_RATE) ** year for year, value in enumerate(flows) if value < 0
    )
    costs += option.assumptions.annual_cost * 0  # running costs are already netted off
    return Appraisal(
        option=option.name,
        cash_flows=flows,
        npv=npv(flows),
        irr=irr(flows),
        payback_years=payback(flows),
        benefit_cost_ratio=round(benefits / costs, 2) if costs > 0 else float("inf"),
        annual_benefit_steady_state=annual_benefit(option.assumptions),
    )


def build_options(
    *,
    recovery_uplift: float,
    officer_days_saved: float,
    restricted_income: float,
) -> list[Option]:
    """The four things the trustees asked to see costed."""
    base = Assumptions(annual_restricted_income=restricted_income)
    return [
        Option(
            "Do nothing",
            "Carry on allocating costs by earliest expiry and writing every bid.",
            base,
        ),
        Option(
            "Bid triage only",
            "Score bids before writing them and spend the fundraising budget on the best.",
            replace(
                base, officer_days_saved=officer_days_saved, build_cost=9_500, annual_cost=1_800
            ),
        ),
        Option(
            "Allocation tool only",
            "Automate the monthly claim against live grants.",
            replace(
                base, recovery_rate_uplift=recovery_uplift, build_cost=16_000, annual_cost=3_400
            ),
        ),
        Option(
            "Both, plus a part-time funding officer",
            "Both tools, and 0.4 FTE to run the pipeline and the claims properly.",
            replace(
                base,
                recovery_rate_uplift=recovery_uplift,
                officer_days_saved=officer_days_saved,
                build_cost=22_000,
                annual_cost=3_400 + 1_800 + 19_600,
            ),
        ),
    ]


def tornado(option: Option, swing: float = 0.3) -> list[dict]:
    """One-at-a-time sensitivity: which assumption would change the answer.

    Each driver is moved up and down by `swing`, everything else held, and the change
    in NPV recorded. The widest bar is where the next piece of evidence should go.
    """
    drivers = (
        "recovery_rate_uplift",
        "officer_days_saved",
        "redeployment_rate",
        "award_per_redeployed_day",
        "annual_cost",
        "build_cost",
    )
    base_npv = appraise(option).npv
    rows = []
    for driver in drivers:
        value = getattr(option.assumptions, driver)
        if value == 0:
            continue
        low = appraise(
            replace(
                option, assumptions=replace(option.assumptions, **{driver: value * (1 - swing)})
            )
        ).npv
        high = appraise(
            replace(
                option, assumptions=replace(option.assumptions, **{driver: value * (1 + swing)})
            )
        ).npv
        rows.append(
            {
                "driver": driver,
                "low": low,
                "high": high,
                "swing": round(abs(high - low), 2),
                "base": base_npv,
            }
        )
    return sorted(rows, key=lambda row: -row["swing"])


def monte_carlo(option: Option, *, runs: int = 10_000, seed: int = 11) -> dict:
    """Uncertainty on the things nobody can promise.

    Three of them matter. How much of the modelled recovery a funder will actually
    accept — a claim recoded after the event is a conversation, not a certainty. How
    much of the released officer time turns into new awards. And whether a small
    finance team can adopt a new monthly process on the timetable the case assumes.
    """
    rng = np.random.default_rng(seed)
    assumptions = option.assumptions
    results = np.empty(runs)
    slow_adoption = (0.0, 0.35, 0.7, 0.9, 1.0)
    for index in range(runs):
        trial = replace(
            assumptions,
            # The modelled recovery is an upper bound: claims get challenged, costs
            # get miscoded, and some months nobody files anything.
            recovery_rate_uplift=assumptions.recovery_rate_uplift
            * rng.triangular(0.15, 0.55, 0.95),
            redeployment_rate=float(np.clip(rng.normal(assumptions.redeployment_rate, 0.18), 0, 1)),
            award_per_redeployed_day=assumptions.award_per_redeployed_day
            * rng.triangular(0.4, 1.0, 1.6),
            annual_cost=assumptions.annual_cost * rng.triangular(0.9, 1.05, 1.6),
            build_cost=assumptions.build_cost * rng.triangular(0.9, 1.1, 2.2),
            # One run in six, the finance team cannot take it on until the next year.
            adoption=slow_adoption if rng.random() < 1 / 6 else assumptions.adoption,
        )
        results[index] = npv(cash_flows(trial))
    return {
        "runs": runs,
        "mean": round(float(results.mean()), 2),
        "p10": round(float(np.percentile(results, 10)), 2),
        "p50": round(float(np.percentile(results, 50)), 2),
        "p90": round(float(np.percentile(results, 90)), 2),
        "probability_positive": round(float((results > 0).mean()), 4),
        "samples": results,
    }

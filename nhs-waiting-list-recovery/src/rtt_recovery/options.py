"""Options appraisal: five ways to close the gap to 70% by March 2027, run through the cohort model and costed.

Costs are illustrative planning assumptions, each with a low / base / high value and a reason (see ASSUMPTIONS);
the impact numbers come from the model and the real data. The scores for deliverability and fairness are
judgements, shown as such and editable on the dashboard.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from functools import cache

import numpy as np

from rtt_recovery import data as D
from rtt_recovery import model as M


@dataclass(frozen=True)
class Assumption:
    key: str
    label: str
    low: float
    base: float
    high: float
    unit: str
    why: str


ASSUMPTIONS = [
    Assumption(
        "cost_admitted",
        "Cost of one extra admitted pathway (operation or procedure, with its outpatient work)",
        3500,
        4500,
        5500,
        "GBP",
        "Typical elective day-case and inpatient prices in the NHS Payment Scheme sit in the low thousands; extra "
        "activity bought at the margin (weekend lists, insourcing, independent sector) costs more than average.",
    ),
    Assumption(
        "cost_non_admitted",
        "Cost of one extra non-admitted pathway (outpatient care that ends without an operation)",
        250,
        400,
        600,
        "GBP",
        "One first appointment plus follow-ups and tests; outpatient first attendances are priced at roughly "
        "GBP 150-300.",
    ),
    Assumption(
        "validation_yield",
        "Share of pathways waiting 12+ weeks that validation finds no longer need treatment",
        0.02,
        0.035,
        0.05,
        "share",
        "Validation checks with patients and records whether they still need care. Yields of a few per cent are "
        "typical; the March 2026 removals were about 100,000 above the monthly average.",
    ),
    Assumption(
        "validation_cost",
        "Cost to validate one pathway (administrative and clinical review)",
        5,
        10,
        20,
        "GBP",
        "Roughly 10-20 minutes of administrator time, with a share needing clinical review.",
    ),
    Assumption(
        "demand_cut",
        "Fall in new referrals from advice and guidance and other referral management",
        0.01,
        0.02,
        0.04,
        "share",
        "Advice and guidance lets a GP ask a specialist before referring; a share of questions end without a "
        "referral. Spread over all specialties the effect on total referrals is small.",
    ),
    Assumption(
        "demand_cost",
        "Cost per referral avoided (specialist time answering advice requests)",
        20,
        40,
        80,
        "GBP",
        "Several advice requests per avoided referral, each taking a few minutes of consultant time.",
    ),
]


def value(key: str, case: str = "base") -> float:
    a = next(a for a in ASSUMPTIONS if a.key == key)
    return getattr(a, case)


def admitted_share(months: int = 12) -> float:
    n = D.national().iloc[-months:]
    return float(n["stops_admitted"].sum() / n["stops"].sum())


def cost_per_pathway(case: str = "base") -> float:
    s = admitted_share()
    return s * value("cost_admitted", case) + (1 - s) * value("cost_non_admitted", case)


@dataclass
class Option:
    key: str
    name: str
    what: str
    scenario: M.Scenario
    pct_mar27: float = 0.0
    over52_mar27: float = 0.0
    waiting_mar27: float = 0.0
    extra_pathways: float = 0.0
    cost_gbp: float = 0.0
    deliverability: int = 3
    fairness: int = 3
    note: str = ""

    def row(self) -> dict:
        d = asdict(self)
        d.pop("scenario")
        d.update({f"scenario_{k}": v for k, v in asdict(self.scenario).items()})
        return d


def _cost(scn: M.Scenario, plan: M.Plan, case: str = "base") -> tuple[float, float]:
    extra = scn.extra_activity * sum(plan.exits)
    cost = extra * cost_per_pathway(case)
    if scn.validation:
        reviewed = D.bins(D.latest())[M.VALIDATION_FROM :].sum()
        cost += reviewed * value("validation_cost", case)
    if scn.demand_change < 0:
        avoided = -scn.demand_change * sum(plan.inflow)
        cost += avoided * value("demand_cost", case)
    return extra, cost


def up(x: float, step: float = 1e-4) -> float:
    return math.ceil(x / step) * step


def appraise(case: str = "base", target: float = 0.70) -> list[Option]:
    """The five options (plus a helper row), run through the model and costed. Cached: treat as read-only."""
    return list(_appraise(case, target))


@cache
def _appraise(case: str, target: float) -> tuple[Option, ...]:
    v, d = value("validation_yield", case), -value("demand_cut", case)
    # Rounded up to 0.01 percentage points so each option clears the target after display rounding.
    need_spread = up(M.required_activity("as_today", target))
    need_targeted = up(M.required_activity("about_to_breach", target))
    need_package = up(M.required_activity("about_to_breach", target, validation=v, demand_change=d))
    options = [
        Option(
            "baseline",
            "Carry on as now",
            "Same activity as the same month last year, grown with the trend.",
            M.Scenario(label="Carry on as now"),
            deliverability=5,
            fairness=3,
            note="No new money; misses the target if the last six months repeat.",
        ),
        Option(
            "validation",
            "Validate the list",
            f"Review every pathway waiting 12+ weeks once; {v:.1%} removed.",
            M.Scenario(validation=v, label="Validate the list"),
            deliverability=4,
            fairness=4,
            note="Cheap and fast, but a one-off: it does not change the flow of patients.",
        ),
        Option(
            "demand",
            "Manage referrals",
            f"Advice and guidance cuts new referrals by {-d:.0%}.",
            M.Scenario(demand_change=d, label="Manage referrals"),
            deliverability=3,
            fairness=3,
            note="Slow to build and small on its own; risk of moving waits into primary care.",
        ),
        Option(
            "activity",
            "Buy extra activity",
            f"{need_spread:.1%} more clock stops, spread like today's activity.",
            M.Scenario(extra_activity=need_spread, label="Buy extra activity"),
            deliverability=2,
            fairness=4,
            note="Reaches 70% on its own, but is the most expensive and needs staff the NHS may not have.",
        ),
        Option(
            "package",
            "Targeted package",
            (
                f"Validation and referral management, plus {need_package:.1%} more "
                "activity aimed at patients at 12-17 weeks, in clinical priority order."
            ),
            M.Scenario(
                extra_activity=need_package,
                focus="about_to_breach",
                validation=v,
                demand_change=d,
                label="Targeted package",
            ),
            deliverability=3,
            fairness=3,
            note="Cheapest way to 70% in the model; must not push aside clinically urgent or long waiters.",
        ),
    ]
    plan = M.forecast_plan(M.next_month(D.latest(), 6))
    for o in options:
        r = M.run(o.scenario)
        at = r.at("2027-03")
        o.pct_mar27, o.over52_mar27, o.waiting_mar27 = at["pct_18"], at["over_52"], at["waiting"]
        o.extra_pathways, o.cost_gbp = _cost(o.scenario, plan, case)
    options.append(
        Option(
            "_targeted_only",
            "Targeted activity only",
            "",
            M.Scenario(extra_activity=need_targeted, focus="about_to_breach"),
        )
    )
    return tuple(options)


CRITERIA = {
    "impact": ("Reaches 70% by March 2027", 0.35),
    "cost": ("Cost", 0.25),
    "long_waits": ("Cuts 52-week waits", 0.15),
    "deliverability": ("Deliverable with today's staff", 0.15),
    "fairness": ("Fair to patients (treats in clinical order)", 0.10),
}


def scores(options: list[Option]) -> dict[str, dict[str, float]]:
    """Score each option 1-5 per criterion: model results are scaled between the worst and best option."""
    real = [o for o in options if not o.key.startswith("_")]

    def scale(vals, higher_better=True):
        lo, hi = min(vals), max(vals)
        if hi == lo:
            return [3.0] * len(vals)
        out = [1 + 4 * (v - lo) / (hi - lo) for v in vals]
        return out if higher_better else [6 - x for x in out]

    impact = scale([o.pct_mar27 for o in real])
    cost = scale([o.cost_gbp for o in real], higher_better=False)
    longw = scale([o.over52_mar27 for o in real], higher_better=False)
    return {
        o.key: {
            "impact": round(impact[i], 2),
            "cost": round(cost[i], 2),
            "long_waits": round(longw[i], 2),
            "deliverability": float(o.deliverability),
            "fairness": float(o.fairness),
        }
        for i, o in enumerate(real)
    }


def robustness(n: int = 5000, seed: int = 7, target: float = 0.70) -> dict:
    """How often each option ranks first when the weights are drawn at random (uniform over all weight mixes).

    Reaching the target is a requirement, so the main figure ranks only the options that reach it; ranking all
    options is shown too.
    """
    rng = np.random.default_rng(seed)
    ops = [o for o in appraise() if not o.key.startswith("_")]
    sc = scores(ops)
    keys = list(CRITERIA)
    w = rng.dirichlet(np.ones(len(keys)), size=n)

    def wins(subset):
        mat = np.array([[sc[o.key][k] for k in keys] for o in subset])
        best = (w @ mat.T).argmax(axis=1)
        return {o.key: float((best == i).mean()) for i, o in enumerate(subset)}

    feasible = [o for o in ops if o.pct_mar27 >= target]
    return {"all": wins(ops), "feasible": wins(feasible), "feasible_keys": [o.key for o in feasible], "draws": n}


def weighted(score: dict[str, float], weights: dict[str, float] | None = None) -> float:
    w = weights or {k: v[1] for k, v in CRITERIA.items()}
    return sum(score[k] * w[k] for k in w) / sum(w.values())

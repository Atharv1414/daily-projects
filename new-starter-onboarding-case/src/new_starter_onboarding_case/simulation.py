"""A discrete-event simulation of onboarding, current state and future state.

Each hire is a small graph of steps. 'Admin' steps queue for a shared pool of HR
administrators who work 7.5 hours a day, so the wait for an admin emerges from the load (and
is worst in hiring peaks); 'external' steps (the candidate signing, a referee replying, the
DBS) are random delays. The current state is calibrated to the mined event log; the future
state changes the steps, not the people.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field, replace

import numpy as np

from .config import ROLES, TARGET_DAYS

WORKDAY_HOURS = 7.5


@dataclass(frozen=True)
class Step:
    name: str
    after: tuple[str, ...]
    kind: str  # "admin" (needs an HR administrator) or "external"
    median: float  # admin: minutes of work; external: days of delay
    sigma: float = 0.6
    rework: float = 0.0  # chance the step has to be done again
    when: str = "all"  # "all", "dbs", "sia", "it"


@dataclass(frozen=True)
class Design:
    name: str
    steps: tuple[Step, ...]
    admins: int
    late_it_request: float = 0.0  # chance IT is asked only once the start date is set


CURRENT = Design(
    "Current: paper, email and branch visits",
    (
        Step("Prepare contract", (), "admin", 35),
        Step("Candidate signs", ("Prepare contract",), "external", 2.4, rework=0.06),
        Step("Book right-to-work visit", ("Candidate signs",), "admin", 20),
        Step("Right-to-work check", ("Book right-to-work visit",), "external", 3.6, 0.5, 0.07),
        Step("Request references", ("Candidate signs",), "admin", 25),
        Step("References back", ("Request references",), "external", 5.6, 0.75),
        Step("Submit DBS", ("Right-to-work check",), "admin", 40, when="dbs"),
        Step("DBS clears", ("Submit DBS",), "external", 9.0, 0.55, 0.04, when="dbs"),
        Step("Verify SIA licence", ("Right-to-work check",), "external", 3.0, when="sia"),
        Step("Set up payroll", ("Right-to-work check", "References back"), "admin", 30),
        Step("Order kit", ("Right-to-work check",), "admin", 15),
        # Kit goes to the branch, then is couriered to the site: slower than the supplier's
        # own delivery time.
        Step("Kit arrives", ("Order kit",), "external", 7.5, 0.6),
        Step("Request IT", ("Candidate signs",), "admin", 10, when="it"),
        Step("IT account ready", ("Request IT",), "external", 3.0, when="it"),
        Step(
            "Book induction",
            ("Right-to-work check", "References back", "DBS clears", "Verify SIA licence"),
            "admin",
            25,
        ),
    ),
    admins=2,
    late_it_request=0.2,
)

FUTURE = Design(
    "Future: digital onboarding with parallel checks",
    (
        Step("Prepare contract", (), "admin", 8),  # generated from the offer record
        Step("Candidate signs", ("Prepare contract",), "external", 0.9, rework=0.02),
        # Digital right-to-work through a certified identity service, in the same journey.
        Step("Right-to-work check", ("Candidate signs",), "external", 0.4, 0.5, 0.03),
        Step("Request references", (), "external", 0.05),  # sent automatically at offer
        Step("References back", ("Request references",), "external", 4.2, 0.7),
        Step("Submit DBS", ("Right-to-work check",), "external", 0.3, when="dbs"),
        Step("DBS clears", ("Submit DBS",), "external", 9.0, 0.55, 0.02, when="dbs"),
        Step("Verify SIA licence", ("Right-to-work check",), "external", 1.0, when="sia"),
        Step("Set up payroll", ("Right-to-work check", "References back"), "external", 0.3),
        Step("Order kit", ("Candidate signs",), "external", 0.1),
        Step("Kit arrives", ("Order kit",), "external", 7.5, 0.6),
        Step("Request IT", ("Candidate signs",), "external", 0.05, when="it"),
        Step("IT account ready", ("Request IT",), "external", 3.0, when="it"),
        Step(
            "Book induction",
            ("Right-to-work check", "References back", "DBS clears", "Verify SIA licence"),
            "admin",
            10,
        ),
    ),
    admins=2,
)


@dataclass
class CaseResult:
    role: str
    days_to_start: float
    ready: bool
    admin_minutes: float
    rework: int
    done: dict[str, float] = field(default_factory=dict)


def _applies(step: Step, needs: dict[str, bool]) -> bool:
    return step.when == "all" or needs[step.when]


def simulate(
    design: Design,
    hires: int = 1650,
    seed: int = 11,
    days: int = 365,
    roles: dict | None = None,
) -> list[CaseResult]:
    """Runs a year of hires through the design. Arrivals are Poisson, heavier in peaks."""
    rng = np.random.default_rng(seed)
    roles = roles or ROLES
    names = list(roles)
    shares = np.array([roles[r]["share"] for r in names])
    shares = shares / shares.sum()
    month_weight = np.array([1.35, 1, 1, 1, 1, 1, 1, 1.2, 1.45, 1.15, 1, 0.8])
    day_weight = month_weight[np.minimum(11, (np.arange(days) * 12) // days)]
    arrivals = np.sort(
        rng.choice(days, size=hires, p=day_weight / day_weight.sum()) + rng.random(hires)
    )

    events: list[tuple[float, int, str, int]] = []  # (time, seq, kind, case)
    seq = 0
    cases: list[dict] = []
    queue: list[tuple[float, int, int, Step]] = []  # FIFO by ready time
    free_admins = design.admins
    by_name = {s.name: s for s in design.steps}
    order = {s.name: n for n, s in enumerate(design.steps)}  # breaks ties the same way every run

    def push(t: float, kind: str, case: int, payload=None) -> None:
        nonlocal seq
        seq += 1
        heapq.heappush(events, (t, seq, kind, case, payload))

    for i, t0 in enumerate(arrivals):
        role = str(rng.choice(names, p=shares))
        spec = roles[role]
        needs = {"dbs": rng.random() < spec["dbs"], "sia": spec["sia"], "it": spec["it"]}
        cases.append(
            {
                "t0": t0,
                "role": role,
                "needs": needs,
                "done": {},
                "admin": 0.0,
                "rework": 0,
                "started": set(),
            }
        )
        push(t0, "arrive", i)

    def ready_steps(c: dict) -> list[Step]:
        out = []
        for s in design.steps:
            if s.name in c["started"] or not _applies(s, c["needs"]):
                continue
            deps = [d for d in s.after if _applies(by_name[d], c["needs"])]
            if all(d in c["done"] for d in deps):
                out.append(s)
        return out

    def start_step(t: float, i: int, s: Step) -> None:
        nonlocal free_admins
        c = cases[i]
        c["started"].add(s.name)
        if s.kind == "admin":
            heapq.heappush(queue, (t, i, order[s.name], s))
        else:
            delay = s.median * math.exp(s.sigma * rng.standard_normal())
            if s.name == "Request IT" and rng.random() < design.late_it_request:
                delay += 9.0 * math.exp(0.4 * rng.standard_normal())
            if rng.random() < s.rework:
                c["rework"] += 1
                delay += s.median * 1.5 * math.exp(0.5 * rng.standard_normal())
            push(t + delay, "finish", i, s.name)

    def dispatch(t: float) -> None:
        nonlocal free_admins
        while free_admins > 0 and queue:
            _, i, _, s = heapq.heappop(queue)
            minutes = s.median * math.exp(0.35 * rng.standard_normal())
            cases[i]["admin"] += minutes
            free_admins -= 1
            # Admin time is spent in working hours: convert minutes to elapsed days.
            push(t + minutes / 60 / WORKDAY_HOURS, "admin_done", i, s.name)

    while events:
        t, _, kind, i, payload = heapq.heappop(events)
        c = cases[i]
        if kind == "admin_done":
            free_admins += 1
            c["done"][payload] = t
        elif kind == "finish":
            c["done"][payload] = t
        for s in ready_steps(c):
            start_step(t, i, s)
        dispatch(t)

    results = []
    for c in cases:
        done = {k: v - c["t0"] for k, v in c["done"].items()}
        clear = done["Book induction"] + 1.0
        start = float(math.ceil(max(TARGET_DAYS, clear)))
        ready = (
            done["Set up payroll"] <= start
            and done["Kit arrives"] <= start
            and (not c["needs"]["it"] or done["IT account ready"] <= start)
        )
        results.append(CaseResult(c["role"], start, ready, c["admin"], c["rework"], done))
    return results


def summarise(results: list[CaseResult]) -> dict:
    d = np.array([r.days_to_start for r in results])
    return {
        "median_days": float(np.median(d)),
        "p90_days": float(np.quantile(d, 0.9)),
        "on_time": float(np.mean(d <= TARGET_DAYS)),
        "ready": float(np.mean([r.ready for r in results])),
        "admin_minutes": float(np.mean([r.admin_minutes for r in results])),
        "rework": float(np.mean([r.rework for r in results])),
    }


def with_admins(design: Design, admins: int) -> Design:
    return replace(design, admins=admins)

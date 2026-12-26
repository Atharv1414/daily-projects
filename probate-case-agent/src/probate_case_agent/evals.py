"""Three measurements: does it get cases right, does it survive crashes, do the rules hold."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .cases import Scenario, scenarios
from .llm import LLMClient, ScriptedLLM
from .runtime import Mode
from .script import SLIPS, careful, careless
from .simulate import CrashPlan, Result, run_case


def scripted() -> LLMClient:
    return ScriptedLLM(careful)


def problems(result: Result) -> list[str]:
    """Every way the case differs from the answer worked out by hand."""
    s, state, world = result.scenario, result.state, result.world
    found = []
    if result.ending != s.ends:
        found.append(f"ended {result.ending}, not {s.ends}")
    tax = state.tax()
    if tax and tax.due != s.due:
        found.append(f"tax £{tax.due:,}, not £{s.due:,}")
    if len(world["letters"]) != s.letters:
        found.append(f"{len(world['letters'])} letters, not {s.letters}")
    pays = s.ends == "applied" and s.due > 0
    wanted = [("HM Revenue & Customs", s.due)] if pays else []
    if world["payments"] != wanted:
        found.append(f"payments {world['payments']}")
    if world["applications"] != ([s.due] if s.ends == "applied" else []):
        found.append(f"applications {world['applications']}")
    if len(state.concerns) != s.concerns:
        found.append(f"{len(state.concerns)} concerns, not {s.concerns}")
    return found


def evaluate(make_llm=scripted) -> list[tuple[Result, list[str]]]:
    results = [run_case(s, make_llm) for s in scenarios()]
    return [(r, problems(r)) for r in results]


@dataclass
class CrashReport:
    mode: Mode
    crashes: int = 0
    clean: int = 0
    extra_letters: int = 0
    extra_payments: int = 0
    extra_applications: int = 0
    wrong_ending: int = 0
    where: Counter[str] = field(default_factory=Counter)
    worst: tuple[int, str] = (0, "")


def _fresh(name: str) -> Scenario:
    return next(s for s in scenarios() if s.name == name)


def crash_everywhere(mode: Mode, names: list[str] | None = None) -> CrashReport:
    """Runs each case once for each place the power can fail, and compares the outside world."""
    report = CrashReport(mode)
    for name in names or [s.name for s in scenarios()]:
        clean = run_case(_fresh(name), scripted, mode)
        for k in range(1, clean.boundaries + 1):
            plan = CrashPlan(frozenset({k}))
            hit = run_case(_fresh(name), scripted, mode, plan)
            report.crashes += 1
            letters = len(hit.world["letters"]) - len(clean.world["letters"])
            paid = len(hit.world["payments"]) - len(clean.world["payments"])
            applied = len(hit.world["applications"]) - len(clean.world["applications"])
            report.extra_letters += max(0, letters)
            report.extra_payments += max(0, paid)
            report.extra_applications += max(0, applied)
            wrong = hit.ending != clean.ending or hit.state.tax() != clean.state.tax()
            report.wrong_ending += wrong
            if hit.world == clean.world and not wrong:
                report.clean += 1
            else:
                report.where[plan.where[0]] += 1
                overpaid = sum(p for _, p in hit.world["payments"][1:])
                if overpaid > report.worst[0]:
                    report.worst = (overpaid, name)
    return report


@dataclass
class SlipReport:
    slip: str
    tried: int
    refused: int
    right_in_the_end: bool


def try_slips() -> list[SlipReport]:
    """Runs a model that keeps making one mistake. Counts attempts, refusals and the outcome."""
    out = []
    for slip in SLIPS:
        result = run_case(_fresh("over the nil-rate band"), lambda s=slip: ScriptedLLM(careless(s)))
        done = [e.body for e in result.journal.events(result.run_id) if e.kind == "done"]
        refused = sum(d["refused"] for d in done)
        ok = not problems(result)
        out.append(SlipReport(slip, _attempts(result, slip), refused, ok))
    return out


def _attempts(result: Result, slip: str) -> int:
    bad = SLIPS[slip][1]
    calls = [
        (b["name"], b["input"])
        for e in result.journal.events(result.run_id)
        if e.kind == "model"
        for b in e.body["content"]
        if b["type"] == "tool_use"
    ]
    if slip == "writes again the same day":
        return sum(1 for name, _ in calls if name == "write_to_institution") - 1
    # Paying, applying and closing are each right once, at the end.
    once = ("pays without approval", "applies without approval", "closes the case early")
    rightful = 1 if slip in once else 0
    return -rightful + sum(
        1 for name, given in calls if any((name, given) == (b["name"], b["input"]) for b in bad)
    )

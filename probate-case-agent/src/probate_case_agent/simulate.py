"""Runs a case from the first letter to the last, moving the calendar, with crashes on request."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from .cases import Scenario
from .errors import Crash
from .estate import CaseState
from .journal import Journal
from .llm import LLMClient
from .runtime import Agent, Limits, Mode

LEASE_SECONDS = 61
MAX_DAYS = 500


@dataclass
class CrashPlan:
    """Cuts the power at chosen boundaries, counted over the whole case."""

    at: frozenset[int] = frozenset()
    seen: int = 0
    where: list[str] = field(default_factory=list)

    def __call__(self, where: str) -> None:
        self.seen += 1
        if self.seen in self.at:
            self.where.append(where)
            raise Crash(where)


@dataclass
class Result:
    scenario: Scenario
    state: CaseState
    status: str
    days: int
    crashes: int
    boundaries: int
    model_calls: int
    cost_usd: float
    journal: Journal
    run_id: str

    @property
    def world(self) -> dict[str, Any]:
        """What actually happened outside, whatever the agent thinks."""
        office = self.scenario.office
        return {
            "letters": sorted(s["to"] for s in office.sent),
            "payments": [(p["to"], p["pounds"]) for p in office.payments],
            "applications": [a["figures"]["due"] for a in office.applications],
        }

    @property
    def ending(self) -> str:
        if self.status != "finished":
            return self.status
        return "applied" if self.state.application else "handed over"


def run_case(
    scenario: Scenario,
    make_llm: Callable[[], LLMClient],
    mode: Mode = Mode.DURABLE,
    plan: CrashPlan | None = None,
    limits: Limits | None = None,
    journal: Journal | None = None,
) -> Result:
    plan = plan or CrashPlan()
    office, case = scenario.office, scenario.case
    journal = journal or Journal()
    started, crashes, attempt = office.today, 0, 1
    llms = [make_llm()]
    run_id = f"{case.case_id}-{attempt}"
    journal.create(run_id, case.as_dict())

    def clock() -> float:
        return crashes * LEASE_SECONDS  # long enough for the dead worker's lease to run out

    while True:
        # Everything the process held in memory is new after a crash. Only the journal survives.
        agent = Agent(journal, office, llms[-1], mode, limits, plan, clock)
        try:
            if agent.due(run_id):
                agent.work(run_id, case)
        except Crash:
            crashes += 1
            llms.append(make_llm())
            if mode is Mode.RESTART:
                attempt += 1
                run_id = f"{case.case_id}-{attempt}"
                journal.create(run_id, case.as_dict())
            continue
        status, wake_on = journal.status(run_id)
        if status in ("finished", "stopped"):
            break
        if agent.due(run_id):
            continue
        ahead = [d for d in (office.next_event_after_today(), wake_on) if d and d > office.today]
        office.today = min(ahead, default=office.today + timedelta(days=1))
        if (office.today - started).days > MAX_DAYS:
            status = "stuck"
            break

    model_events = [e for r in journal.runs() for e in journal.events(r) if e.kind == "model"]
    return Result(
        scenario=scenario,
        state=CaseState.replay(case, journal.facts(run_id)),
        status=status,
        days=(office.today - started).days,
        crashes=crashes,
        boundaries=plan.seen,
        model_calls=sum(getattr(m, "calls", 0) for m in llms),
        cost_usd=sum(e.body["cost_usd"] for e in model_events),
        journal=journal,
        run_id=run_id,
    )

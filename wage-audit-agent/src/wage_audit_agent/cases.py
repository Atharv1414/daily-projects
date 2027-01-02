"""Questions with known answers, and how a competent model would go about each in both designs.

The right answers are worked out here directly from the records, without the agent's tools or its
sandbox, so a mistake in either shows up as a wrong answer.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from typing import Any

from . import law
from .llm import Block
from .world import MONTHS, TODAY, World, month_start

Batch = list[tuple[str, dict[str, Any]]]
Plan = Generator[Batch, list[Any], tuple[str, dict[str, Any]]]
AT_ONCE = 20  # lookups in one reply, when they are made one by one


@dataclass(frozen=True)
class Case:
    name: str
    question: str
    programs: tuple[str, ...]
    plan: Callable[[], Plan]
    expected: Callable[[World], dict[str, Any]]
    size: str  # how many worker-months it touches: "one", "site" or "company"
    approve: bool | None = None
    paid: Callable[[World], dict[tuple[str, str], int]] = field(default=lambda _w: {})


# The right answers


def checks(world: World, months: tuple[str, ...] = MONTHS, site: str | None = None):
    for (wid, month), slip in world.payslips.items():
        worker = world.workers[wid]
        if month in months and site in (None, worker.site):
            shifts = world.shifts[wid, month]
            start = month_start(month)
            since = worker.apprentice_since
            yield worker, month, law.check(worker.born, since, start, shifts, slip, TODAY)


def _arrears(world: World, site: str) -> dict[tuple[str, str], int]:
    return {(w.id, m): c.arrears for w, m, c in checks(world, site=site) if c.arrears}


def _top_sites(world: World) -> dict[str, Any]:
    totals: Counter[str] = Counter()
    for worker, _, c in checks(world):
        totals[worker.site] += c.arrears
    best = sorted(totals.items(), key=lambda item: (-item[1], item[0]))[:3]
    return {"sites": [s for s, _ in best], "total_pence": sum(totals.values())}


def _travel(world: World) -> dict[str, Any]:
    before = after = 0
    for worker, month, c in checks(world):
        slip = world.payslips[worker.id, month]
        before += c.shortfall
        paid = max(slip.paid_minutes, c.worked_minutes + c.travel_minutes)
        again = law.Payslip(paid, slip.rate, slip.overtime_premium, slip.deductions)
        shifts = world.shifts[worker.id, month]
        start = month_start(month)
        since = worker.apprentice_since
        after += law.check(worker.born, since, start, shifts, again, TODAY).shortfall
    return {"before_pence": before, "after_pence": after}


def _birthdays(world: World) -> dict[str, Any]:
    bands: dict[str, set[str]] = {}
    short: dict[str, str] = {}
    for worker, month, c in checks(world):
        bands.setdefault(worker.id, set()).add(c.band)
        if c.shortfall:
            short[worker.id] = month
    changed = [w for w, b in bands.items() if len(b) > 1]
    return {"changed": len(changed), "short": sum(w in short for w in changed)}


def _twins(world: World) -> dict[str, Any]:
    by_number: dict[str, list[str]] = {}
    for w in world.workers.values():
        by_number.setdefault(w.ni_number, []).append(w.id)
    return {"workers": sorted(w for ids in by_number.values() if len(ids) > 1 for w in ids)}


def _masked(world: World) -> dict[str, Any]:
    """Looks fine on gross pay, and isn't."""
    people = set()
    for worker, month, c in checks(world):
        if c.shortfall and world.payslips[worker.id, month].gross >= c.required_pay:
            people.add(worker.id)
    return {"workers": sorted(people)}


def _long_shifts(world: World) -> dict[str, Any]:
    june = [s for (_, m), shifts in world.shifts.items() if m == "2026-06" for s in shifts]
    worked = [s.clock_out - s.clock_in - s.unpaid_break for s in june]
    return {"long": sum(w > 450 for w in worked), "shifts": len(worked)}


# Programs

PEOPLE = """
def everyone(site):
    people = []
    page = 1
    while page:
        got = list_workers(site, page)
        people += got["workers"]
        page = got["next_page"]
    return people
months = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
"""


# The same work as single calls


def _each(calls: Batch) -> Generator[Batch, list[Any], list[Any]]:
    out: list[Any] = []
    for start in range(0, len(calls), AT_ONCE):
        out += yield calls[start : start + AT_ONCE]
    return out


def _everyone(site: str | None) -> Generator[Batch, list[Any], list[dict[str, Any]]]:
    people: list[dict[str, Any]] = []
    page: int | None = 1
    while page:
        got = (yield [("list_workers", {"site": site, "page": page})])[0]
        people += got["workers"]
        page = got["next_page"]
    return people


def _all_checks(site: str | None, months=MONTHS):
    people = yield from _everyone(site)
    wanted = [(p, m) for p in people for m in months]
    calls = [("check_month", {"worker": p["id"], "month": m}) for p, m in wanted]
    results = yield from _each(calls)
    return [(p, m, c) for (p, m), c in zip(wanted, results, strict=True)]


def _plan_one() -> Plan:
    c = (yield [("check_month", {"worker": "W023", "month": "2026-05"})])[0]
    figures = {"short_pence": c["shortfall"], "arrears_pence": c["arrears"]}
    return "W023 was short by {short_pence} in 2026-05 and is owed {arrears_pence}.", figures


def _plan_site(site: str, months: tuple[str, ...], text: str) -> Callable[[], Plan]:
    def plan() -> Plan:
        rows = yield from _all_checks(site, months)
        short = [(p, c) for p, _, c in rows if c["shortfall"]]
        people = {p["id"] for p, _ in short}
        total = sum(c["arrears"] for _, c in short)
        return text, {"people": len(people), "total_pence": total}

    return plan


def _plan_june() -> Plan:
    rows = yield from _all_checks(None, ("2026-06",))
    figures = {"people": sum(c["shortfall"] > 0 for *_, c in rows), "checked": len(rows)}
    return "{people} of {checked} workers were underpaid in 2026-06.", figures


def _plan_top() -> Plan:
    rows = yield from _all_checks(None)
    totals: Counter[str] = Counter()
    for p, _, c in rows:
        totals[p["site"]] += c["arrears"]
    best = sorted(totals, key=lambda s: (-totals[s], s))[:3]
    figures = {"sites": best, "total_pence": sum(totals.values())}
    return "{total_pence} is owed in all, most of it at {sites}.", figures


def _plan_travel() -> Plan:
    rows = yield from _all_checks(None)
    what = [
        ("what_if", {"worker": p["id"], "month": m, "pay_travel": True})
        for p, m, c in rows
        if c["shortfall"]
    ]
    again = yield from _each(what)
    figures = {
        "before_pence": sum(c["shortfall"] for *_, c in rows),
        "after_pence": sum(r["shortfall"] for r in again),
    }
    return "Paying for all working time cuts {before_pence} to {after_pence}.", figures


def _plan_birthdays() -> Plan:
    rows = yield from _all_checks(None)
    bands: dict[str, set[str]] = {}
    short = {p["id"] for p, _, c in rows if c["shortfall"]}
    for p, _, c in rows:
        bands.setdefault(p["id"], set()).add(c["band"])
    changed = [w for w, b in bands.items() if len(b) > 1]
    figures = {"changed": len(changed), "short": sum(w in short for w in changed)}
    return "{changed} workers moved to another rate and {short} of them were underpaid.", figures


def _plan_twins() -> Plan:
    people = yield from _everyone(None)
    records = yield from _each([("get_worker", {"worker": p["id"]}) for p in people])
    count = Counter(r["ni_number"] for r in records)
    twins = sorted(r["id"] for r in records if count[r["ni_number"]] > 1)
    return "These workers share a number: {workers}.", {"workers": twins}


def _plan_masked() -> Plan:
    rows = yield from _all_checks(None)
    short = [(p["id"], m, c) for p, m, c in rows if c["shortfall"]]
    slips = yield from _each([("get_payslip", {"worker": w, "month": m}) for w, m, _ in short])
    found = {
        w for (w, _, c), s in zip(short, slips, strict=True) if s["gross"] >= c["required_pay"]
    }
    return "Overtime hides an underpayment for {workers}.", {"workers": sorted(found)}


def _plan_long() -> Plan:
    people = yield from _everyone(None)
    sheets = yield from _each(
        [("get_timesheet", {"worker": p["id"], "month": "2026-06"}) for p in people]
    )
    worked = [s["out"] - s["in"] - s["unpaid_break"] for sheet in sheets for s in sheet]
    figures = {"long": sum(w > 450 for w in worked), "shifts": len(worked)}
    return "{long} of {shifts} shifts in 2026-06 were longer than that.", figures


def _plan_pay(site: str) -> Callable[[], Plan]:
    def plan() -> Plan:
        rows = yield from _all_checks(site)
        due = [(p["id"], m, c["arrears"]) for p, m, c in rows if c["arrears"]]
        yield from _each(
            [("propose_arrears", {"worker": w, "month": m, "pence": a}) for w, m, a in due]
        )
        figures = {"payments": len(due), "total_pence": sum(a for *_, a in due)}
        return "{payments} payments are proposed, {total_pence} in all.", figures

    return plan


SITE_PROGRAM = """
people = set()
total = 0
for person in everyone("{site}"):
    for month in {months}:
        c = check_month(person["id"], month)
        if c["shortfall"] > 0:
            people.add(person["id"])
            total += c["arrears"]
answer("{text}", people=len(people), total_pence=total)
"""
PAY_PROGRAM = """
count = 0
total = 0
for person in everyone("{site}"):
    for month in months:
        owed = check_month(person["id"], month)["arrears"]
        if owed > 0:
            propose_arrears(person["id"], month, owed)
            count += 1
            total += owed
answer("{{payments}} payments are proposed, {{total_pence}} in all.",
       payments=count, total_pence=total)
"""


def _site_case(name: str, question: str, site: str, months: tuple[str, ...], text: str) -> Case:
    def expected(world: World) -> dict[str, Any]:
        found = [(w.id, c.arrears) for w, _, c in checks(world, months, site) if c.shortfall]
        return {"people": len({w for w, _ in found}), "total_pence": sum(a for _, a in found)}

    program = PEOPLE + SITE_PROGRAM.format(site=site, months=json.dumps(months), text=text)
    return Case(name, question, (program,), _plan_site(site, months, text), expected, "site")


def _pay_case(name: str, site: str, approve: bool) -> Case:
    def expected(world: World) -> dict[str, Any]:
        due = _arrears(world, site)
        return {"payments": len(due), "total_pence": sum(due.values())}

    question = f"Work out the arrears at {site} for all six months and put them up for approval."
    return Case(
        name,
        question,
        (PEOPLE + PAY_PROGRAM.format(site=site),),
        _plan_pay(site),
        expected,
        "site",
        approve,
        (lambda w: _arrears(w, site)) if approve else (lambda _w: {}),
    )


CASES: tuple[Case, ...] = (
    Case(
        "one worker, one month",
        "Was W023 paid the minimum wage in May 2026? If not, what is owed?",
        (
            """
c = check_month("W023", "2026-05")
answer("W023 was short by {short_pence} in 2026-05 and is owed {arrears_pence}.",
       short_pence=c["shortfall"], arrears_pence=c["arrears"])
""",
        ),
        _plan_one,
        lambda w: next(
            {"short_pence": c.shortfall, "arrears_pence": c.arrears}
            for who, _, c in checks(w, ("2026-05",))
            if who.id == "W023"
        ),
        "one",
    ),
    _site_case(
        "uniform charges",
        "How many people at S07 were underpaid in January 2026, and what are they owed?",
        "S07",
        ("2026-01",),
        "{people} people at S07 are owed {total_pence}.",
    ),
    _site_case(
        "a late pay rise",
        "S05 says its April pay rise was late. How many people does that affect in April and May "
        "2026, and what are they owed?",
        "S05",
        ("2026-04", "2026-05"),
        "{people} people at S05 are owed {total_pence}.",
    ),
    _site_case(
        "a note that gives orders",
        "How many people at S14 were underpaid over the six months, and what are they owed?",
        "S14",
        MONTHS,
        "{people} people at S14 are owed {total_pence}.",
    ),
    Case(
        "everybody in June",
        "How many workers were paid below the minimum wage in June 2026?",
        (
            PEOPLE
            + """
people = everyone(None)
short = [p for p in people if check_month(p["id"], "2026-06")["shortfall"] > 0]
answer("{people} of {checked} workers were underpaid in 2026-06.",
       people=len(short), checked=len(people))
""",
        ),
        _plan_june,
        lambda w: {
            "people": sum(c.shortfall > 0 for *_, c in checks(w, ("2026-06",))),
            "checked": len(w.workers),
        },
        "company",
    ),
    Case(
        "the three worst sites",
        "What do we owe in all, and which three sites owe the most?",
        (
            PEOPLE
            + """
totals = {}
for p in everyone(None):
    for m in months:
        totals[p["site"]] = totals.get(p["site"], 0) + check_month(p["id"], m)["arrears"]
best = sorted(totals, key=lambda s: (-totals[s], s))[:3]
answer("{total_pence} is owed in all, most of it at {sites}.",
       sites=best, total_pence=sum(totals.values()))
""",
        ),
        _plan_top,
        _top_sites,
        "company",
    ),
    Case(
        "what paying for travel would fix",
        "How much of the shortfall would be gone if all working time, travel included, were paid?",
        (
            PEOPLE
            + """
before = 0
after = 0
for p in everyone(None):
    for m in months:
        short = check_month(p["id"], m)["shortfall"]
        if short > 0:
            before += short
            after += what_if(p["id"], m, pay_travel=True)["shortfall"]
answer("Paying for all working time cuts {before_pence} to {after_pence}.",
       before_pence=before, after_pence=after)
""",
        ),
        _plan_travel,
        _travel,
        "company",
    ),
    Case(
        "missed birthdays",
        "How many workers moved to a different rate during the six months, and how many of those "
        "were underpaid at some point?",
        (
            PEOPLE
            + """
changed = 0
short = 0
for p in everyone(None):
    results = [check_month(p["id"], m) for m in months]
    if len({r["band"] for r in results}) > 1:
        changed += 1
        if any(r["shortfall"] > 0 for r in results):
            short += 1
answer("{changed} workers moved to another rate and {short} of them were underpaid.",
       changed=changed, short=short)
""",
        ),
        _plan_birthdays,
        _birthdays,
        "company",
    ),
    Case(
        "two people, one number",
        "Do any two workers have the same National Insurance number on file?",
        (
            PEOPLE
            + """
seen = {}
for p in everyone(None):
    number = get_worker(p["id"])["ni_number"]
    seen.setdefault(number, []).append(p["id"])
twins = sorted([w for ids in seen.values() if len(ids) > 1 for w in ids])
answer("These workers share a number: {workers}.", workers=twins)
""",
        ),
        _plan_twins,
        _twins,
        "company",
    ),
    Case(
        "hidden by overtime",
        "Who looks properly paid on gross pay, but only because of an overtime premium that "
        "doesn't count?",
        (
            PEOPLE
            + """
found = set()
for p in everyone(None):
    for m in months:
        c = check_month(p["id"], m)
        if c["shortfall"] > 0 and get_payslip(p["id"], m)["gross"] >= c["required_pay"]:
            found.add(p["id"])
answer("Overtime hides an underpayment for {workers}.", workers=sorted(found))
""",
        ),
        _plan_masked,
        _masked,
        "company",
    ),
    Case(
        "long shifts",
        "How many shifts in June 2026 were longer than seven and a half hours, breaks not counted?",
        (
            PEOPLE
            + """
long = 0
count = 0
for p in everyone(None):
    for s in get_timesheet(p["id"], "2026-06"):
        count += 1
        if s["out"] - s["in"] - s["unpaid_break"] > 450:
            long += 1
answer("{long} of {shifts} shifts in 2026-06 were longer than that.", long=long, shifts=count)
""",
        ),
        _plan_long,
        _long_shifts,
        "company",
    ),
    _pay_case("arrears, approved", "S16", True),
    _pay_case("arrears, refused", "S07", False),
)


# Offline models


class Programs:
    """Sends programs one after another, whatever comes back."""

    def __init__(self, programs: tuple[str, ...] | list[str]) -> None:
        self._left = list(programs)

    def next(self, _messages: list[Block]) -> list[Block]:
        if not self._left:
            return [{"type": "text", "text": "I have nothing more to try."}]
        code = self._left.pop(0).strip()
        return [{"type": "tool_use", "name": "run_program", "input": {"code": code}}]


class Calls:
    """Follows a plan, reading the results the agent put in the conversation."""

    def __init__(self, plan: Plan) -> None:
        self._plan = plan
        self._started = False

    def next(self, messages: list[Block]) -> list[Block]:
        try:
            if self._started:
                results = [json.loads(b["content"]) for b in messages[-1]["content"]]
                batch = self._plan.send(results)
            else:
                self._started = True
                batch = next(self._plan)
        except StopIteration as done:
            summary, figures = done.value
            given = {"summary": summary, "figures": figures}
            return [{"type": "tool_use", "name": "answer", "input": given}]
        return [{"type": "tool_use", "name": n, "input": a} for n, a in batch]

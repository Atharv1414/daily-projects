"""A deterministic reader: follows the plan through the facts of the retrieved passages, and nothing
else.

It stands in for an LLM reader so that results are repeatable and every difference between systems
is attributable to retrieval. It refuses rather than guesses: if a hop is not supported by a
retrieved passage, the answer is a refusal that says which link was missing. Every answer cites the
passages it used.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .corpus import Passage
from .extraction import extract_all
from .graph import FactTable
from .planner import Plan

PERSON_RELATIONS = {"convenor", "head", "director"}


@dataclass
class Answer:
    text: str
    refused: bool
    citations: list[str] = field(default_factory=list)
    reason: str = ""
    trace: list[str] = field(default_factory=list)


def read(plan: Plan, passages: list[Passage]) -> Answer:
    table = FactTable.build(extract_all(passages), passages)
    if plan.kind == "unknown":
        return Answer("", True, reason="I could not work out what the question is asking about.")
    if plan.kind == "compare":
        return _compare(plan, table)
    return _follow(plan, table)


def _follow(plan: Plan, table: FactTable) -> Answer:
    current = plan.start[0]
    cites: list[str] = []
    trace: list[str] = []
    for i, relation in enumerate(plan.path):
        subject = f"level:{current}" if relation == "pass_mark" else current
        facts = table.get(subject, relation)
        if not facts:
            what = (
                "an email address"
                if relation == "email"
                else f"the {relation.replace('_', ' ')} of {current}"
            )
            return Answer("", True, cites, f"The passages I found do not give {what}.", trace)
        objects = sorted({f.obj for f in facts})
        if len(objects) > 1 and i < len(plan.path) - 1:
            return Answer(
                "",
                True,
                cites,
                f"{current} has more than one {relation}: {', '.join(objects)}.",
                trace,
            )
        fact = facts[0]
        cites.append(fact.pid)
        value = fact.obj
        if relation == "prereq" and value == "none":
            return Answer(
                "none" if i == len(plan.path) - 1 else "",
                i < len(plan.path) - 1,
                cites,
                f"{current} has no prerequisite.",
                trace,
            )
        if relation in PERSON_RELATIONS:
            person = table.resolve_person(value)
            if person is None:
                return Answer(
                    "",
                    True,
                    cites,
                    f"{value} is named, but no staff directory entry I found confirms who.",
                    trace,
                )
            cites.append(table.homes[person])
            value = person
        trace.append(f"{current} --{relation}--> {value}")
        current = value
    return Answer(current, False, _unique(cites), trace=trace)


def _compare(plan: Plan, table: FactTable) -> Answer:
    values = {}
    cites = []
    for code in plan.start[:2]:
        facts = table.get(code, "credits")
        if not facts:
            return Answer(
                "", True, cites, f"The passages I found do not give the credits of {code}."
            )
        values[code] = int(facts[0].obj)
        cites.append(facts[0].pid)
    a, b = plan.start[:2]
    if values[a] == values[b]:
        return Answer("equal", False, cites, trace=[f"{a}={values[a]}", f"{b}={values[b]}"])
    winner = a if values[a] > values[b] else b
    return Answer(winner, False, cites, trace=[f"{a}={values[a]}", f"{b}={values[b]}"])


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))

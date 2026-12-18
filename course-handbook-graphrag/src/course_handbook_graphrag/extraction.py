"""Turning handbook prose into (subject, relation, object, passage) facts.

Rule-based on purpose: the handbook phrases each fact in a handful of ways, and a precise extractor
whose errors can be counted (see `extraction_scores`) is a better foundation for a graph than a
model whose errors cannot. People are kept exactly as written ("Dr Okafor"); resolving a mention to
a person is the graph's job.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .corpus import PASS_MARK, Passage, World
from .text import MODULE_CODE

STAFF = r"(?:Dr|Prof) [A-Z][a-z]+(?: [A-Z][a-z]+)?"
OFFICE = r"[A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)* \d\.\d{2}[A-G]?"


@dataclass(frozen=True)
class Fact:
    subject: str
    relation: str
    obj: str
    pid: str


def _first(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        m = re.search(p, text)
        if m:
            return m.group(1)
    return None


def extract(passage: Passage, titles: dict[str, str]) -> list[Fact]:
    """Facts stated in one passage. `titles` maps module titles to codes, for prerequisites named by
    title.
    """
    t = passage.text
    facts: list[Fact] = []

    def add(subject: str, relation: str, obj: str | None) -> None:
        if obj is not None:
            facts.append(Fact(subject, relation, obj, passage.pid))

    if passage.kind == "module":
        code = MODULE_CODE.match(t).group(1)
        add(code, "title", passage.heading.split(" ", 1)[1])
        add(
            code,
            "credits",
            _first([r"(\d+)-credit module", r"Credits: (\d+)", r"worth (\d+) credits"], t),
        )
        add(code, "level", _first([r"at level (\d)", r"Level: (\d)", r"This level (\d) module"], t))
        semester = _first(
            [r"taught in the (\w+) semester", r"Semester: ([\w-]+)", r"runs in the (\w+) semester"],
            t,
        )
        if semester is None and "year-long block" in t:
            semester = "Year-long"
        add(code, "semester", semester)
        add(
            code,
            "department",
            _first(
                [
                    r"Department of ([A-Z][a-z]+)",
                    r"Department: ([A-Z][a-z]+)",
                    r"run by the ([A-Z][a-z]+) department",
                ],
                t,
            ),
        )
        add(
            code,
            "convenor",
            _first(
                [
                    rf"Module convenor: ({STAFF})\.",
                    rf"convened by ({STAFF})\.",
                    rf"Module leader: ({STAFF})\.",
                ],
                t,
            ),
        )
        exam = (
            "100"
            if "100% examination" in t
            else "0"
            if "entirely by coursework" in t
            else _first([r"(\d+)% examination", r"examination counts for (\d+)%"], t)
        )
        add(code, "exam", exam)
        clause = _first(
            [
                r"Prerequisite: ([^.]+)\.",
                r"Students must have passed (.+?) before taking",
                r"Requires ([^.]+)\.",
            ],
            t,
        )
        if clause:
            found = set(MODULE_CODE.findall(clause))
            rest = MODULE_CODE.sub(" ", clause)
            for title in sorted(titles, key=len, reverse=True):
                if re.search(rf"\b{re.escape(title)}\b", rest):
                    found.add(titles[title])
                    rest = rest.replace(title, " ")
            for c in sorted(found):
                add(code, "prereq", c)
        elif re.search(r"no prerequisite|Open to all students", t, re.I):
            add(code, "prereq", "none")
    elif passage.kind == "person":
        name = passage.heading
        add(name, "office", _first([rf"Office:? ({OFFICE})", rf"can be found in ({OFFICE})"], t))
        add(
            name,
            "role",
            _first(
                [
                    r"(?:, |\(|Role: )"
                    r"((?:Professor and Head of Department|Senior Lecturer|Lecturer|Reader))"
                ],
                t,
            ),
        )
        add(
            name,
            "department",
            _first(
                [
                    r"in ([A-Z][a-z]+)\. Office",
                    r"Department of ([A-Z][a-z]+)\)",
                    r"Department: ([A-Z][a-z]+)\.",
                ],
                t,
            ),
        )
    elif passage.kind == "department":
        dept = passage.heading.removeprefix("Department of ")
        add(
            dept,
            "head",
            _first([rf"Head of department: ({STAFF})\.", rf"head of department is ({STAFF})\."], t),
        )
        add(
            dept,
            "building",
            _first(
                [r"based in the ([A-Z][\w ]+?)\.", r"Department of [A-Z][a-z]+, ([A-Z][\w ]+?)\."],
                t,
            ),
        )
    elif passage.kind == "programme":
        name = passage.heading
        add(name, "director", _first([rf"Programme director: ({STAFF})\."], t))
        add(name, "department", _first([r"in the Department of ([A-Z][a-z]+)"], t))
        for c in MODULE_CODE.findall(t):
            add(name, "compulsory", c)
    elif passage.kind == "regulation" and passage.entity == "R4.1":
        for level, mark in re.findall(r"at Level (\d) \([^)]*\) is (\d+)%", t):
            add(f"level:{level}", "pass_mark", mark)
    return facts


def extract_all(passages: list[Passage]) -> list[Fact]:
    titles = {p.heading.split(" ", 1)[1]: p.entity for p in passages if p.kind == "module"}
    return [f for p in passages for f in extract(p, titles)]


def gold_facts(world: World) -> set[tuple[str, str, str]]:
    """What the extractor should find, from the world itself (people as full names)."""
    g: set[tuple[str, str, str]] = set()
    dept_name = {c: d.name for c, d in world.departments.items()}
    for m in world.modules.values():
        g |= {
            (m.code, "credits", str(m.credits)),
            (m.code, "level", str(m.level)),
            (m.code, "semester", m.semester),
            (m.code, "department", dept_name[m.dept]),
            (m.code, "convenor", world.people[m.convenor].name),
            (m.code, "exam", str(m.exam_weight)),
            (m.code, "title", m.title),
        }
        g |= {(m.code, "prereq", c) for c in m.prereqs} or {(m.code, "prereq", "none")}
    for p in world.people.values():
        g |= {
            (p.name, "office", p.office),
            (p.name, "role", p.role),
            (p.name, "department", dept_name[p.dept]),
        }
    for d in world.departments.values():
        g |= {(d.name, "head", world.people[d.head].name), (d.name, "building", d.building)}
    for pr in world.programmes.values():
        g |= {
            (pr.name, "director", world.people[pr.director].name),
            (pr.name, "department", dept_name[pr.dept]),
        }
        g |= {(pr.name, "compulsory", c) for c in pr.compulsory}
    g |= {(f"level:{lv}", "pass_mark", str(mark)) for lv, mark in PASS_MARK.items()}
    return g


def resolve_people(facts: list[Fact], people: dict[str, str]) -> set[tuple[str, str, str]]:
    """Facts as triples with staff mentions mapped to full names (`people`: mention -> name)."""
    return {(f.subject, f.relation, people.get(f.obj, f.obj)) for f in facts}


def extraction_scores(world: World) -> dict[str, float]:
    facts = extract_all(world.passages)
    aliases = {}
    for p in world.people.values():
        aliases[p.name] = p.name
        aliases[f"{p.title} {p.last}"] = p.name
    got = resolve_people(facts, aliases)
    gold = gold_facts(world)
    tp = len(got & gold)
    precision = tp / len(got) if got else 0.0
    recall = tp / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "facts": len(got),
        "gold": len(gold),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }

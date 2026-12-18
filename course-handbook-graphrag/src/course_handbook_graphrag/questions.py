"""Seeded question sets with gold answers and gold supporting passages, computed from the world.

Development questions are about the first four departments and use the "dev" wordings; held-out test
questions are about the other four departments, and half of them use paraphrased wordings that were
written before the planner's lexicon and never shown to it during tuning.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .corpus import PASS_MARK, World

DEV_DEPTS = ("CMP", "MTH", "PHY", "ECN")
TEST_DEPTS = ("HIS", "LAW", "PSY", "ENG")


@dataclass(frozen=True)
class Question:
    qid: str
    text: str
    kind: str
    hops: int  # passages needed to answer (1 for refusals)
    answer: str  # normalised; "REFUSE" when the handbook does not say
    support: tuple[str, ...]  # passage ids that together contain the answer
    split: str
    wording: str  # "dev" or "paraphrase"


# kind -> (hops, dev wording, paraphrase wording). {m} module code, {g} programme name, {a}/{b} two
# codes.
TEMPLATES: dict[str, tuple[int, str, str]] = {
    "credits": (1, "How many credits is {m} worth?", "What is the credit value of {m}?"),
    "semester": (1, "In which semester is {m} taught?", "When in the year does {m} run?"),
    "convenor": (1, "Who is the convenor of {m}?", "Who leads the module {m}?"),
    "exam": (
        1,
        "What percentage of {m} is assessed by examination?",
        "How much of the mark for {m} comes from the exam?",
    ),
    "prereq_credits": (
        2,
        "How many credits is the prerequisite of {m} worth?",
        "What is the credit value of the module you must pass before {m}?",
    ),
    "prereq_convenor": (
        2,
        "Who is the convenor of the prerequisite of {m}?",
        "Who leads the module required before {m}?",
    ),
    "convenor_office": (
        2,
        "Where is the office of the convenor of {m}?",
        "Which room would I find the module leader of {m} in?",
    ),
    "pass_mark": (2, "What is the pass mark for {m}?", "What mark do I need to pass {m}?"),
    "dept_head": (
        2,
        "Who is the head of department for {m}?",
        "Who heads the department that runs {m}?",
    ),
    "director_office": (
        2,
        "Where is the office of the programme director of {g}?",
        "In which room is the director of {g} based?",
    ),
    "prereq_convenor_office": (
        3,
        "Where is the office of the convenor of the prerequisite of {m}?",
        "Which room is the module leader of the module required before {m} in?",
    ),
    "head_office": (
        3,
        "Where is the office of the head of department for {m}?",
        "In which room is the head of the department that runs {m}?",
    ),
    "prereq_prereq_convenor": (
        3,
        "Who is the convenor of the prerequisite of the prerequisite of {m}?",
        "Who leads the module required before the module required before {m}?",
    ),
    "compare_credits": (
        2,
        "Which is worth more credits, {a} or {b}?",
        "Does {a} or {b} carry the larger credit value?",
    ),
    "missing_module": (1, "Who is the convenor of {x}?", "Who leads the module {x}?"),
    "missing_fact": (
        2,
        "What is the email address of the convenor of {m}?",
        "How do I email the module leader of {m}?",
    ),
}


def build_questions(world: World, seed: int = 7, per_kind: int = 6) -> list[Question]:
    rng = random.Random(seed)
    by_entity = {p.entity: p.pid for p in world.passages}
    reg = by_entity["R4.1"]
    out: list[Question] = []

    def mod_pid(code: str) -> str:
        return by_entity[code]

    def single_prereq(m) -> str | None:
        return m.prereqs[0] if len(m.prereqs) == 1 else None

    for split, depts in (("dev", DEV_DEPTS), ("test", TEST_DEPTS)):
        mods = [m for m in world.modules.values() if m.dept in depts]
        progs = [g for g in world.programmes.values() if g.dept in depts]
        for kind, (hops, dev_text, para_text) in TEMPLATES.items():
            made = 0
            attempts = 0
            while made < per_kind and attempts < 500:
                attempts += 1
                m = rng.choice(mods)
                answer: str | None = None
                support: tuple[str, ...] = ()
                fill = {"m": m.code}
                conv = world.people[m.convenor]
                pre = world.modules.get(single_prereq(m) or "")
                if kind == "credits":
                    answer, support = str(m.credits), (mod_pid(m.code),)
                elif kind == "semester":
                    answer, support = m.semester, (mod_pid(m.code),)
                elif kind == "convenor":
                    answer, support = conv.name, (mod_pid(m.code), by_entity[conv.pid])
                elif kind == "exam":
                    answer, support = str(m.exam_weight), (mod_pid(m.code),)
                elif kind == "prereq_credits" and pre:
                    answer, support = str(pre.credits), (mod_pid(m.code), mod_pid(pre.code))
                elif kind == "prereq_convenor" and pre:
                    p = world.people[pre.convenor]
                    answer, support = p.name, (mod_pid(m.code), mod_pid(pre.code), by_entity[p.pid])
                elif kind == "convenor_office":
                    answer, support = conv.office, (mod_pid(m.code), by_entity[conv.pid])
                elif kind == "pass_mark":
                    answer, support = str(PASS_MARK[m.level]), (mod_pid(m.code), reg)
                elif kind == "dept_head":
                    head = world.people[world.departments[m.dept].head]
                    answer, support = head.name, (mod_pid(m.code), by_entity[m.dept])
                elif kind == "director_office":
                    g = rng.choice(progs)
                    d = world.people[g.director]
                    fill = {"g": g.name}
                    answer, support = d.office, (by_entity[g.pid], by_entity[d.pid])
                elif kind == "prereq_convenor_office" and pre:
                    p = world.people[pre.convenor]
                    answer, support = (
                        p.office,
                        (mod_pid(m.code), mod_pid(pre.code), by_entity[p.pid]),
                    )
                elif kind == "head_office":
                    head = world.people[world.departments[m.dept].head]
                    answer, support = (
                        head.office,
                        (mod_pid(m.code), by_entity[m.dept], by_entity[head.pid]),
                    )
                elif kind == "prereq_prereq_convenor" and pre and single_prereq(pre):
                    pp = world.modules[single_prereq(pre)]
                    p = world.people[pp.convenor]
                    answer, support = (
                        p.name,
                        (mod_pid(m.code), mod_pid(pre.code), mod_pid(pp.code), by_entity[p.pid]),
                    )
                elif kind == "compare_credits":
                    other = rng.choice(mods)
                    if other.code != m.code and other.credits != m.credits:
                        fill = {"a": m.code, "b": other.code}
                        answer = m.code if m.credits > other.credits else other.code
                        support = (mod_pid(m.code), mod_pid(other.code))
                elif kind == "missing_module":
                    fake = f"{m.dept}{m.level}{rng.randint(60, 99)}{rng.randint(0, 9)}"
                    if fake not in world.modules:
                        fill = {"x": fake}
                        answer, support = "REFUSE", ()
                elif kind == "missing_fact":
                    answer, support = "REFUSE", ()
                if answer is None:
                    continue
                wording = "dev" if split == "dev" or made % 2 == 0 else "paraphrase"
                template = dev_text if wording == "dev" else para_text
                text = template.format(**fill)
                if any(q.text == text for q in out):
                    continue
                out.append(
                    Question(
                        f"{split}-{kind}-{made}",
                        text,
                        kind,
                        len(support) or hops,
                        answer,
                        support,
                        split,
                        wording,
                    )
                )
                made += 1
    return out

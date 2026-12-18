"""Evaluation: answer accuracy, wrong answers versus refusals, support recall, citation precision,
latency.
"""

from __future__ import annotations

import random
import statistics
from collections import defaultdict
from dataclasses import dataclass

from .bm25 import BM25
from .corpus import World
from .planner import plan
from .questions import Question
from .reader import read
from .retrievers import FlatBM25, GraphRetriever, IterativeBM25, Retriever
from .text import normalise


@dataclass(frozen=True)
class Outcome:
    qid: str
    system: str
    correct: bool
    refused: bool
    wrong: bool  # answered, and the answer was wrong: the costly failure
    support_recall: float
    full_support: bool
    citation_precision: float | None
    ms: float
    question: Question


def make_systems(world: World, k1: float = 1.4, b: float = 0.7) -> list[Retriever]:
    index = BM25(world.passages, k1=k1, b=b)
    return [FlatBM25(index), IterativeBM25(index), GraphRetriever(world.passages, index)]


def run(
    world: World, questions: list[Question], systems: list[Retriever], k: int = 5
) -> list[Outcome]:
    programmes = [g.name for g in world.programmes.values()]
    out = []
    for system in systems:
        for q in questions:
            p = plan(q.text, programmes)
            r = system.retrieve(q.text, p, k)
            a = read(p, r.passages)
            got = "REFUSE" if a.refused else a.text
            correct = normalise(got) == normalise(q.answer)
            gold = set(q.support)
            ids = set(r.ids)
            recall = len(gold & ids) / len(gold) if gold else 1.0
            cites = set(a.citations) if not a.refused else set()
            precision = len(cites & gold) / len(cites) if cites and gold else None
            out.append(
                Outcome(
                    q.qid,
                    system.name,
                    correct,
                    a.refused,
                    not a.refused and not correct,
                    recall,
                    gold <= ids,
                    precision,
                    r.ms,
                    q,
                )
            )
    return out


def summarise(outcomes: list[Outcome]) -> dict[str, dict[str, float]]:
    by = defaultdict(list)
    for o in outcomes:
        by[o.system].append(o)
    table = {}
    for name, rows in by.items():
        answerable = [o for o in rows if o.question.answer != "REFUSE"]
        refuse = [o for o in rows if o.question.answer == "REFUSE"]
        cps = [o.citation_precision for o in rows if o.citation_precision is not None]
        table[name] = {
            "questions": len(rows),
            "accuracy": sum(o.correct for o in rows) / len(rows),
            "answerable_accuracy": sum(o.correct for o in answerable) / len(answerable),
            "wrong_answer_rate": sum(o.wrong for o in answerable) / len(answerable),
            "false_refusal_rate": sum(o.refused for o in answerable) / len(answerable),
            "refusal_recall": sum(o.refused for o in refuse) / len(refuse) if refuse else 1.0,
            "support_recall": statistics.mean(o.support_recall for o in answerable),
            "full_support": sum(o.full_support for o in answerable) / len(answerable),
            "citation_precision": statistics.mean(cps) if cps else 0.0,
            "p50_ms": statistics.median(o.ms for o in rows),
        }
    return table


def by_group(outcomes: list[Outcome], key) -> dict[str, dict[str, float]]:
    groups = defaultdict(lambda: defaultdict(list))
    for o in outcomes:
        groups[o.system][key(o)].append(o.correct)
    return {s: {g: sum(v) / len(v) for g, v in sorted(d.items())} for s, d in groups.items()}


def paired_bootstrap(
    outcomes: list[Outcome], a: str, b: str, iters: int = 4000, seed: int = 1
) -> tuple[float, float, float]:
    """Mean accuracy difference a - b over the same questions, with a 95% percentile interval."""
    xa = {o.qid: o.correct for o in outcomes if o.system == a}
    xb = {o.qid: o.correct for o in outcomes if o.system == b}
    ids = sorted(xa.keys() & xb.keys())
    diffs = [int(xa[i]) - int(xb[i]) for i in ids]
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(iters))
    return statistics.mean(diffs), means[int(0.025 * iters)], means[int(0.975 * iters) - 1]


def tune_bm25(world: World, dev: list[Question], k: int = 5) -> tuple[float, float, float]:
    """Grid-search BM25's k1 and b on the dev split for the iterative baseline (its best case)."""
    best = (0.0, 1.4, 0.7)
    for k1 in (0.9, 1.2, 1.4, 1.8):
        for b in (0.4, 0.55, 0.7, 0.85):
            systems = [s for s in make_systems(world, k1, b) if s.name == "iterative-bm25"]
            acc = summarise(run(world, dev, systems, k))["iterative-bm25"]["accuracy"]
            if acc > best[0] + 1e-9:
                best = (acc, k1, b)
    return best

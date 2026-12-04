"""Scores systems on the question set and calibrates the refusal threshold on dev only."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, replace

from .answer import Answer, PolicyQA, Settings
from .citations import check
from .corpus import FACTS, build_corpus
from .questions import FACT_BY_KEY, Question, build_questions
from .text import quantities

SYSTEMS: tuple[Settings, ...] = (
    Settings(
        "naive RAG (windows, BM25, no dates)",
        chunking="window",
        mode="bm25",
        temporal=False,
        abstain=False,
    ),
    Settings("hybrid, no dates", chunking="clause", mode="hybrid", temporal=False, abstain=True),
    Settings("point-in-time, BM25 only", chunking="clause", mode="bm25"),
    Settings("point-in-time, window chunks", chunking="window", mode="hybrid"),
    Settings("point-in-time hybrid (full)"),
)


@dataclass
class Scores:
    system: str
    split: str
    dated: int
    value_accuracy: float
    accuracy_when_answered: float
    version_accuracy: float
    hit_at_1: float
    hit_at_5: float
    mrr: float
    citations_ok: float
    undated_correct: float
    out_of_scope_refused: float
    before_cover_refused: float
    false_refusals: float
    ms_per_question: float


def gold_cid(q: Question) -> str | None:
    fact = FACT_BY_KEY.get(q.fact or "")
    return f"{q.version}§{fact.clause}" if fact and q.version else None


def judge(q: Question, a: Answer, clauses: dict) -> dict[str, bool | float]:
    """Per-question outcome. A dated answer is right only if it states this edition's value for
    the fact."""
    out: dict[str, bool | float] = {}
    if q.kind == "dated":
        gold = gold_cid(q)
        ranks = [h.rank for h in a.hits if gold in h.chunk.clauses]
        rank = ranks[0] if ranks else None
        out["value"] = a.kind == "answer" and q.expected_value() in quantities(a.text)
        out["version"] = a.version == q.version
        out["hit1"] = rank == 1
        out["hit5"] = rank is not None and rank <= 5
        out["rr"] = 1 / rank if rank else 0.0
        report = check(a.text, clauses, q.version)
        out["citations"] = a.kind == "answer" and report.ok and gold in report.cited
        out["refused"] = a.kind == "refuse"
    elif q.kind == "undated":
        fact = FACT_BY_KEY[q.fact]
        stated = set(quantities(a.text))
        if fact.varies:
            out["correct"] = a.kind == "clarify" and set(fact.values) <= stated
        else:
            out["correct"] = a.kind == "answer" and fact.values[0] in stated
        out["refused"] = a.kind == "refuse"
    else:
        out["refused"] = a.kind == "refuse"
    return out


def score(
    settings: Settings, questions: list[Question], split: str, qa: PolicyQA | None = None
) -> Scores:
    clauses_list = build_corpus()
    qa = qa or PolicyQA(clauses_list, settings)
    clauses = {c.cid: c for c in clauses_list}
    subset = [q for q in questions if q.split == split]
    started = time.perf_counter()
    judged = [(q, judge(q, qa.ask(q.text), clauses)) for q in subset]
    elapsed = time.perf_counter() - started

    def mean(kind: str, key: str) -> float:
        xs = [float(j[key]) for q, j in judged if q.kind == kind]
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    answerable = [j for q, j in judged if q.kind in ("dated", "undated")]
    answered = [j for q, j in judged if q.kind == "dated" and not j["refused"]]
    when_answered = round(sum(j["value"] for j in answered) / len(answered), 4) if answered else 0.0
    return Scores(
        settings.name,
        split,
        sum(q.kind == "dated" for q, _ in judged),
        mean("dated", "value"),
        when_answered,
        mean("dated", "version"),
        mean("dated", "hit1"),
        mean("dated", "hit5"),
        mean("dated", "rr"),
        mean("dated", "citations"),
        mean("undated", "correct"),
        mean("out_of_scope", "refused"),
        mean("before_cover", "refused"),
        round(sum(j["refused"] for j in answerable) / len(answerable), 4),
        round(1000 * elapsed / len(subset), 2),
    )


def calibrate(
    settings: Settings, questions: list[Question]
) -> tuple[float, list[tuple[float, float, float]]]:
    """Picks the evidence threshold that best separates out-of-scope questions from answerable
    ones on dev:
    maximises (out-of-scope refused) − 2 × (answerable refused), because refusing a customer a
    real answer costs
    more than letting an off-topic question through to a cautious answer. Among equally good
    thresholds it takes
    the middle one, leaving the widest margin on both sides."""
    dev = [
        q for q in questions if q.split == "dev" and q.kind in ("dated", "undated", "out_of_scope")
    ]
    base = PolicyQA(build_corpus(), replace(settings, abstain=False))
    covers = []
    for q in dev:
        a = base.ask(q.text)
        covers.append((q.kind == "out_of_scope", a.evidence))
    curve = []
    for t in [x / 10 for x in range(0, 81)]:
        refused_oos = sum(1 for oos, c in covers if oos and c < t) / max(
            1, sum(oos for oos, _ in covers)
        )
        refused_ok = sum(1 for oos, c in covers if not oos and c < t) / max(
            1, sum(not oos for oos, _ in covers)
        )
        curve.append((t, refused_oos, refused_ok))
    top = max(round(a - 2 * b, 6) for _, a, b in curve)
    tied = [t for t, a, b in curve if round(a - 2 * b, 6) == top]
    return tied[len(tied) // 2], curve


def run_all(seed: int = 7) -> dict:
    questions = build_questions(seed)
    full = SYSTEMS[-1]
    threshold, curve = calibrate(full, questions)
    systems = [replace(s, evidence_threshold=threshold) for s in SYSTEMS]
    results = [asdict(score(s, questions, split)) for s in systems for split in ("dev", "test")]
    return {
        "seed": seed,
        "questions": len(questions),
        "facts": len(FACTS),
        "threshold": threshold,
        "calibration": [
            {"threshold": t, "out_of_scope_refused": a, "answerable_refused": b}
            for t, a, b in curve
        ],
        "results": results,
    }

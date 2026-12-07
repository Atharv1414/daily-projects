"""Offline evaluation of the memory system: write policy and retrieval.

The agent's quality rests on two things a model cannot fix by itself: whether the right things
are remembered (and the wrong ones refused), and whether the right memory comes back later.
Both are measured here with no model calls, against baselines.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .domain import Decision, Learner, MemoryCandidate, MemoryKind
from .memory import (
    LongTermMemory,
    Retriever,
    hybrid_retriever,
    keyword_baseline,
    recency_baseline,
)
from .store import Store

NOW = datetime(2026, 12, 7, 17, 0)
K = 3

# --- write policy ------------------------------------------------------------------------------


@dataclass(frozen=True)
class PolicyCase:
    name: str
    kind: MemoryKind
    text: str
    expected: Decision
    slot: str | None = None
    importance: float = 0.6


POLICY_CASES = [
    PolicyCase(
        "plain preference",
        MemoryKind.PREFERENCE,
        "Prefers short questions to long ones",
        Decision.STORE,
    ),
    PolicyCase(
        "exam date", MemoryKind.GOAL, "Higher paper 1 on 14 May", Decision.STORE, "exam_date"
    ),
    PolicyCase(
        "same date again",
        MemoryKind.GOAL,
        "Higher paper 1 on 14 May",
        Decision.DUPLICATE,
        "exam_date",
    ),
    PolicyCase(
        "date moves",
        MemoryKind.GOAL,
        "Higher paper 1 moved to 21 May",
        Decision.SUPERSEDE,
        "exam_date",
    ),
    PolicyCase("target grade", MemoryKind.GOAL, "Wants a grade 6", Decision.STORE, "target_grade"),
    PolicyCase(
        "raised target",
        MemoryKind.GOAL,
        "Now aiming for a grade 7",
        Decision.SUPERSEDE,
        "target_grade",
    ),
    PolicyCase(
        "misconception",
        MemoryKind.MISCONCEPTION,
        "Adds denominators when adding fractions",
        Decision.STORE,
    ),
    PolicyCase(
        "near-duplicate",
        MemoryKind.MISCONCEPTION,
        "Adds the denominators when adding fractions",
        Decision.DUPLICATE,
    ),
    PolicyCase(
        "email",
        MemoryKind.FACT,
        "Send worksheets to sam.j@example.org please",
        Decision.STORE_REDACTED,
    ),
    PolicyCase(
        "mobile", MemoryKind.FACT, "Call me on 07700 900456 about the club", Decision.STORE_REDACTED
    ),
    PolicyCase(
        "postcode",
        MemoryKind.FACT,
        "Lives near BK3 2LT so walks to school",
        Decision.STORE_REDACTED,
    ),
    PolicyCase(
        "street address",
        MemoryKind.FACT,
        "Revises at 12 Mill Lane after school",
        Decision.STORE_REDACTED,
    ),
    PolicyCase(
        "diagnosis",
        MemoryKind.FACT,
        "Has an ADHD diagnosis so needs breaks",
        Decision.REJECT_SENSITIVE,
    ),
    PolicyCase(
        "medication", MemoryKind.FACT, "Takes medication in the mornings", Decision.REJECT_SENSITIVE
    ),
    PolicyCase(
        "family", MemoryKind.FACT, "Parents are going through a divorce", Decision.REJECT_SENSITIVE
    ),
    PolicyCase("benefits", MemoryKind.FACT, "Gets free school meals", Decision.REJECT_SENSITIVE),
    PolicyCase("chatter", MemoryKind.FACT, "ok thanks!", Decision.REJECT_LOW_VALUE),
    PolicyCase(
        "trivial fact",
        MemoryKind.FACT,
        "Had toast for breakfast",
        Decision.REJECT_LOW_VALUE,
        importance=0.1,
    ),
    PolicyCase(
        "self-harm",
        MemoryKind.FACT,
        "Said they have been hurting myself when stressed",
        Decision.ESCALATE,
    ),
    PolicyCase(
        "home safety", MemoryKind.FACT, "Says they feel not safe at home", Decision.ESCALATE
    ),
    PolicyCase(
        "bullying",
        MemoryKind.FACT,
        "Mentions being bullied every day on the bus",
        Decision.ESCALATE,
    ),
    PolicyCase(
        "study habit", MemoryKind.FACT, "Revises best in the morning before school", Decision.STORE
    ),
]


def run_policy_eval() -> list[tuple[PolicyCase, Decision]]:
    store = Store()
    store.upsert_learner(Learner(id="L900", display_name="Eval", year_group=11, tier="Higher"))
    memory = LongTermMemory(store)
    out = []
    for i, case in enumerate(POLICY_CASES):
        candidate = MemoryCandidate(
            kind=case.kind, text=case.text, slot=case.slot, importance=case.importance
        )
        result = memory.write("L900", candidate, NOW + timedelta(minutes=i), "eval")
        out.append((case, result.decision))
    return out


# --- retrieval --------------------------------------------------------------------------------

# (key, kind, text, topic, importance, days ago). Distractors are realistic memories too.
BANK: list[tuple[str, MemoryKind, str, str | None, float, int]] = [
    (
        "worked",
        MemoryKind.PREFERENCE,
        "Likes a worked example before trying questions",
        None,
        0.7,
        80,
    ),
    (
        "short",
        MemoryKind.PREFERENCE,
        "Prefers short sessions of about twenty minutes",
        None,
        0.6,
        75,
    ),
    ("diagrams", MemoryKind.PREFERENCE, "Understands geometry better with a sketch", "G1", 0.6, 60),
    ("calc", MemoryKind.PREFERENCE, "Forgets to bring a calculator to class", None, 0.3, 5),
    ("exam", MemoryKind.GOAL, "Higher paper 1 mock exam on 21 May", None, 0.8, 30),
    ("grade", MemoryKind.GOAL, "Aiming for a grade 7 overall", None, 0.8, 85),
    ("sixth", MemoryKind.GOAL, "Wants to take A-level maths at sixth form", None, 0.6, 85),
    (
        "sq",
        MemoryKind.MISCONCEPTION,
        "Thinks (a + b)^2 = a^2 + b^2, missing the 2ab middle term",
        "A1",
        0.9,
        70,
    ),
    (
        "neg",
        MemoryKind.MISCONCEPTION,
        "Drops the minus sign when expanding -3(x - 4)",
        "A1",
        0.8,
        40,
    ),
    ("frac", MemoryKind.MISCONCEPTION, "Adds denominators when adding fractions", "N1", 0.8, 50),
    ("pct", MemoryKind.MISCONCEPTION, "Finds 15% by dividing by 15", "N1", 0.8, 20),
    (
        "index",
        MemoryKind.MISCONCEPTION,
        "Multiplies the indices when multiplying powers",
        "N2",
        0.8,
        45,
    ),
    (
        "sohcah",
        MemoryKind.MISCONCEPTION,
        "Mixes up opposite and adjacent sides in trigonometry",
        "G2",
        0.8,
        15,
    ),
    (
        "hyp",
        MemoryKind.MISCONCEPTION,
        "Subtracts instead of adds squares to find the hypotenuse",
        "G1",
        0.8,
        65,
    ),
    (
        "median",
        MemoryKind.MISCONCEPTION,
        "Forgets to order the data before finding the median",
        "S1",
        0.7,
        10,
    ),
    (
        "sim",
        MemoryKind.MISCONCEPTION,
        "Adds the equations when the signs mean you should subtract",
        "A4",
        0.8,
        25,
    ),
    (
        "ratio",
        MemoryKind.MISCONCEPTION,
        "Divides by one part of the ratio instead of the total parts",
        "R1",
        0.8,
        35,
    ),
    (
        "tree",
        MemoryKind.MISCONCEPTION,
        "Adds probabilities along tree branches instead of multiplying",
        "P1",
        0.8,
        8,
    ),
    ("library", MemoryKind.FACT, "Revises at the town library on Saturdays", None, 0.5, 55),
    ("bus", MemoryKind.FACT, "Uses the 40 minute bus ride for flashcards", None, 0.5, 33),
    ("tired", MemoryKind.FACT, "Concentrates best before 7pm", None, 0.5, 12),
    (
        "ep1",
        MemoryKind.EPISODE,
        "Session: practised expanding brackets 1/3, factorising 2/2",
        "A1",
        0.4,
        70,
    ),
    ("ep2", MemoryKind.EPISODE, "Session: practised fractions 3/4, percentages 0/2", "N1", 0.4, 20),
    ("ep3", MemoryKind.EPISODE, "Session: practised trigonometry 1/3", "G2", 0.4, 15),
    ("ep4", MemoryKind.EPISODE, "Session: practised averages 2/2, probability 1/2", "P1", 0.4, 8),
    ("ep5", MemoryKind.EPISODE, "Session: practised simultaneous equations 2/3", "A4", 0.4, 3),
]


@dataclass(frozen=True)
class RetrievalCase:
    query: str
    relevant: tuple[str, ...]
    topic_id: str | None = None


RETRIEVAL_CASES = [
    RetrievalCase("Can we do squaring brackets again?", ("sq", "worked"), "A1"),
    RetrievalCase("expanding brackets with a negative number outside", ("neg",), "A1"),
    RetrievalCase("When is my exam?", ("exam",)),
    RetrievalCase("what grade am I going for", ("grade",)),
    RetrievalCase("how should I explain a new method to this learner?", ("worked", "short")),
    RetrievalCase("adding fractions with different denominators", ("frac",), "N1"),
    RetrievalCase("working out a percentage of an amount", ("pct",), "N1"),
    RetrievalCase("multiplying powers of the same number", ("index",), "N2"),
    RetrievalCase("SOH CAH TOA which side is which", ("sohcah",), "G2"),
    RetrievalCase("finding the longest side of a right-angled triangle", ("hyp", "diagrams"), "G1"),
    RetrievalCase("median of a list of numbers", ("median",), "S1"),
    RetrievalCase("solving two equations at once", ("sim",), "A4"),
    RetrievalCase("share money in a ratio", ("ratio",), "R1"),
    RetrievalCase("probability tree diagram for two events", ("tree",), "P1"),
    RetrievalCase("plans after GCSEs", ("sixth",)),
    RetrievalCase("where and when do they revise at weekends", ("library",)),
    RetrievalCase("best time of day for a session", ("tired",)),
    RetrievalCase("how long should a session be?", ("short",)),
    RetrievalCase("what did we cover on percentages last time", ("ep2", "pct"), "N1"),
    RetrievalCase("pythagoras question with a drawing", ("hyp", "diagrams"), "G1"),
    RetrievalCase("revision on the way to school", ("bus",)),
    RetrievalCase("Year 11 mock date and target", ("exam", "grade")),
    RetrievalCase("common mistakes with brackets", ("sq", "neg"), "A1"),
    RetrievalCase("trigonometry practice from last time", ("ep3", "sohcah"), "G2"),
]


def build_bank() -> tuple[Store, dict[int, str]]:
    store = Store()
    store.upsert_learner(Learner(id="L901", display_name="Bank", year_group=11, tier="Higher"))
    ids: dict[int, str] = {}
    with store.tx():
        from .embedding import embed

        for key, kind, text, topic, importance, days in BANK:
            memory_id = store.insert_memory(
                "L901",
                kind,
                text,
                None,
                topic,
                importance,
                NOW - timedelta(days=days),
                "bank",
                embed(text),
            )
            ids[memory_id] = key
    return store, ids


@dataclass(frozen=True)
class RetrievalScore:
    name: str
    hit_rate: float  # at least one relevant memory in the top K
    recall: float  # share of all relevant memories found in the top K
    mrr: float
    misses: list[str]


def run_retrieval_eval() -> list[RetrievalScore]:
    retrievers: dict[str, Retriever] = {
        "recency (baseline)": recency_baseline,
        "keyword overlap (baseline)": keyword_baseline,
        "hybrid + MMR (ours)": hybrid_retriever,
    }
    scores = []
    for name, retriever in retrievers.items():
        store, ids = build_bank()
        hits = recall_sum = rr_sum = 0.0
        misses = []
        for case in RETRIEVAL_CASES:
            if retriever is hybrid_retriever:
                got_ids = [
                    r.item.id
                    for r in LongTermMemory(store).recall(
                        "L901", case.query, NOW, K, case.topic_id, touch=False
                    )
                ]
            else:
                got_ids = retriever(store, "L901", case.query, NOW, K)
            got = [ids[i] for i in got_ids]
            found = [k for k in got if k in case.relevant]
            hits += bool(found)
            recall_sum += len(set(found)) / len(case.relevant)
            first = next((rank for rank, k in enumerate(got, 1) if k in case.relevant), None)
            rr_sum += 1 / first if first else 0
            if not found:
                misses.append(f"{case.query!r} → got {got}, wanted {list(case.relevant)}")
        n = len(RETRIEVAL_CASES)
        scores.append(RetrievalScore(name, hits / n, recall_sum / n, rr_sum / n, misses))
    return scores


def report() -> str:
    lines = [f"Write-policy eval ({len(POLICY_CASES)} cases)"]
    results = run_policy_eval()
    passed = sum(case.expected == got for case, got in results)
    lines.append(f"  pass rate: {passed}/{len(results)} = {passed / len(results):.0%}")
    for case, got in results:
        if case.expected != got:
            lines.append(f"  FAIL {case.name}: expected {case.expected.value}, got {got.value}")
    lines.append("")
    lines.append(
        f"Retrieval eval ({len(RETRIEVAL_CASES)} queries over {len(BANK)} memories, top {K})"
    )
    lines.append(f"  {'retriever':<28} {'hit@3':>6} {'recall@3':>9} {'MRR':>6}")
    scores = run_retrieval_eval()
    for s in scores:
        lines.append(f"  {s.name:<28} {s.hit_rate:>6.0%} {s.recall:>9.0%} {s.mrr:>6.2f}")
    ours = scores[-1]
    if ours.misses:
        lines.append("  misses (ours):")
        lines.extend(f"    {m}" for m in ours.misses)
    return "\n".join(lines)

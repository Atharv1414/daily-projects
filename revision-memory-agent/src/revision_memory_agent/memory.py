"""Long-term memory (what the coach knows across sessions) and short-term memory (this session).

Long-term writes go through the policy, then de-duplication, then slot supersession.
Retrieval is hybrid: similarity + importance + recency, a boost for the topic being worked on,
then maximal-marginal-relevance so three near-identical memories never crowd out a fourth.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np

from .domain import Decision, MemoryCandidate, MemoryItem, MemoryKind
from .embedding import cosine, embed, tokens
from .policy import screen
from .store import Store

DUPLICATE_THRESHOLD = 0.9
HALF_LIFE_DAYS = 30.0
MAX_ACTIVE_PER_LEARNER = 150


@dataclass(frozen=True)
class WriteResult:
    decision: Decision
    reason: str
    memory_id: int | None = None
    superseded_id: int | None = None
    escalation_id: int | None = None


@dataclass(frozen=True)
class Recalled:
    item: MemoryItem
    score: float
    similarity: float


Weights = tuple[float, float, float]  # similarity, importance, recency


class LongTermMemory:
    def __init__(
        self, store: Store, weights: Weights = (0.6, 0.25, 0.15), mmr_lambda: float = 0.75
    ):
        self.store = store
        self.weights = weights
        self.mmr_lambda = mmr_lambda

    # writing ------------------------------------------------------------------------------
    def write(
        self,
        learner_id: str,
        candidate: MemoryCandidate,
        now: datetime,
        session_id: str | None = None,
    ) -> WriteResult:
        verdict = screen(candidate)
        if verdict.decision is Decision.ESCALATE:
            escalation = self.store.add_escalation(learner_id, now, "possible risk", session_id)
            self.store.audit(now, learner_id, "escalate", {"escalation": escalation})
            return WriteResult(Decision.ESCALATE, verdict.reason, escalation_id=escalation)
        if verdict.decision in (Decision.REJECT_SENSITIVE, Decision.REJECT_LOW_VALUE):
            self.store.audit(now, learner_id, "reject", {"why": verdict.reason})
            return WriteResult(verdict.decision, verdict.reason)

        text = verdict.text
        vector = embed(text)
        if candidate.slot:
            existing = self.store.active_slot(learner_id, candidate.slot)
            if existing and _same(existing.text, text):
                return WriteResult(Decision.DUPLICATE, "same value already held", existing.id)
            if existing:
                with self.store.tx() as c:
                    # Free the old row's slot first so the partial unique index allows the new one.
                    c.execute("UPDATE memories SET slot = NULL WHERE id = ?", (existing.id,))
                    new_id = self.store.insert_memory(
                        learner_id,
                        candidate.kind,
                        text,
                        candidate.slot,
                        candidate.topic_id,
                        candidate.importance,
                        now,
                        session_id,
                        vector,
                    )
                    c.execute(
                        "UPDATE memories SET superseded_by = ?, slot = ? WHERE id = ?",
                        (new_id, f"{candidate.slot}#old{existing.id}", existing.id),
                    )
                self.store.audit(now, learner_id, "supersede", {"old": existing.id, "new": new_id})
                return WriteResult(
                    Decision.SUPERSEDE, f"replaces #{existing.id}", new_id, existing.id
                )

        for item, other in self.store.memories(learner_id):
            if item.kind == candidate.kind and cosine(vector, other) >= DUPLICATE_THRESHOLD:
                self.store.touch([item.id], now)
                return WriteResult(Decision.DUPLICATE, f"near-duplicate of #{item.id}", item.id)

        with self.store.tx():
            memory_id = self.store.insert_memory(
                learner_id,
                candidate.kind,
                text,
                candidate.slot,
                candidate.topic_id,
                candidate.importance,
                now,
                session_id,
                vector,
            )
        self.store.audit(now, learner_id, "store", {"memory": memory_id, "policy": verdict.reason})
        self._evict(learner_id, now)
        return WriteResult(verdict.decision, verdict.reason, memory_id)

    def _evict(self, learner_id: str, now: datetime) -> None:
        """Keep the active set bounded: drop the memories with the lowest retention value."""
        active = [m for m, _ in self.store.memories(learner_id)]
        excess = len(active) - MAX_ACTIVE_PER_LEARNER
        if excess <= 0:
            return
        ranked = sorted(active, key=lambda m: retention(m, now))
        doomed = [m.id for m in ranked[:excess]]
        with self.store.tx() as c:
            c.executemany("DELETE FROM memories WHERE id = ?", [(i,) for i in doomed])
        self.store.audit(now, learner_id, "evict", {"memories": doomed})

    # reading ------------------------------------------------------------------------------
    def recall(
        self,
        learner_id: str,
        query: str,
        now: datetime,
        k: int = 4,
        topic_id: str | None = None,
        kinds: Sequence[MemoryKind] | None = None,
        touch: bool = True,
    ) -> list[Recalled]:
        q = embed(query)
        pool: list[tuple[Recalled, np.ndarray]] = []
        w_sim, w_imp, w_rec = self.weights
        for item, vector in self.store.memories(learner_id):
            if kinds and item.kind not in kinds:
                continue
            sim = cosine(q, vector)
            score = w_sim * sim + w_imp * item.importance + w_rec * recency(item, now)
            if topic_id and item.topic_id == topic_id:
                score += 0.15
            pool.append((Recalled(item, score, sim), vector))
        chosen = mmr(pool, k, self.mmr_lambda)
        if touch and chosen:
            self.store.touch([r.item.id for r in chosen], now)
        return chosen

    def forget_learner(self, learner_id: str, now: datetime) -> dict[str, int]:
        """Right to erasure: all memories, attempts and schedules for the learner, atomically."""
        counts: dict[str, int] = {}
        with self.store.tx() as c:
            for table in ("memories", "attempts", "reviews"):
                counts[table] = c.execute(
                    f"DELETE FROM {table} WHERE learner_id = ?", (learner_id,)
                ).rowcount
        self.store.audit(now, learner_id, "erase", counts)
        return counts

    def export(self, learner_id: str) -> dict[str, Any]:
        """Subject access request: everything held, in plain JSON."""
        items = [m for m, _ in self.store.memories(learner_id, include_superseded=True)]
        return {
            "learner_id": learner_id,
            "memories": [json.loads(m.model_dump_json()) for m in items],
            "attempts": [json.loads(a.model_dump_json()) for a in self.store.attempts(learner_id)],
            "escalations_on_record": len(self.store.escalations(learner_id)),
        }


def _same(a: str, b: str) -> bool:
    return tokens(a) == tokens(b)


def recency(item: MemoryItem, now: datetime) -> float:
    last = item.last_used_at or item.created_at
    days = max(0.0, (now - last).total_seconds() / 86_400)
    return math.exp(-math.log(2) * days / HALF_LIFE_DAYS)


def retention(item: MemoryItem, now: datetime) -> float:
    """Episodes fade fastest; misconceptions and goals are kept longest."""
    weight = {
        MemoryKind.EPISODE: 0.5,
        MemoryKind.FACT: 0.8,
        MemoryKind.PREFERENCE: 1.0,
        MemoryKind.GOAL: 1.2,
        MemoryKind.MISCONCEPTION: 1.2,
    }[item.kind]
    return weight * (item.importance + recency(item, now) + 0.05 * min(item.use_count, 10))


def mmr(pool: list[tuple[Recalled, np.ndarray]], k: int, lam: float) -> list[Recalled]:
    chosen: list[tuple[Recalled, np.ndarray]] = []
    remaining = sorted(pool, key=lambda p: -p[0].score)
    while remaining and len(chosen) < k:
        best, best_value = 0, -math.inf
        for i, (r, vec) in enumerate(remaining):
            redundancy = max((cosine(vec, v) for _, v in chosen), default=0.0)
            value = lam * r.score - (1 - lam) * redundancy
            if value > best_value:
                best, best_value = i, value
        chosen.append(remaining.pop(best))
    return [r for r, _ in chosen]


# Baselines for the retrieval eval ------------------------------------------------------------
Retriever = Callable[[Store, str, str, datetime, int], list[int]]


def recency_baseline(store: Store, learner_id: str, query: str, now: datetime, k: int) -> list[int]:
    items = [m for m, _ in store.memories(learner_id)]
    return [m.id for m in sorted(items, key=lambda m: m.created_at, reverse=True)[:k]]


def keyword_baseline(store: Store, learner_id: str, query: str, now: datetime, k: int) -> list[int]:
    q = set(query.lower().split())
    scored = [
        (len(q & set(m.text.lower().split())), -m.id, m.id) for m, _ in store.memories(learner_id)
    ]
    return [i for _, _, i in sorted(scored, reverse=True)[:k]]


def hybrid_retriever(store: Store, learner_id: str, query: str, now: datetime, k: int) -> list[int]:
    return [r.item.id for r in LongTermMemory(store).recall(learner_id, query, now, k, touch=False)]


# Short-term memory -----------------------------------------------------------------------------
Message = dict[str, Any]


def estimate_tokens(value: Any) -> int:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return max(1, len(text) // 4)


class ShortTermMemory:
    """The live conversation, folded into a running summary when it outgrows its token budget.

    Folding only ever cuts at a plain user message, so a tool_use is never separated from its
    tool_result (the API rejects that).
    """

    def __init__(self, budget_tokens: int = 3000, keep_exchanges: int = 2) -> None:
        self.budget_tokens = budget_tokens
        self.keep_exchanges = keep_exchanges
        self.messages: list[Message] = []
        self.summary_lines: list[str] = []
        self.folds = 0

    def add(self, message: Message) -> None:
        self.messages.append(message)

    def tokens(self) -> int:
        return estimate_tokens(self.messages) + estimate_tokens(self.summary_lines)

    def maybe_fold(self) -> bool:
        if self.tokens() <= self.budget_tokens:
            return False
        starts = [
            i
            for i, m in enumerate(self.messages)
            if m["role"] == "user" and isinstance(m["content"], str)
        ]
        if len(starts) <= self.keep_exchanges:
            return False
        cut = starts[-self.keep_exchanges]
        self.summary_lines.extend(summarise(self.messages[:cut]))
        self.summary_lines = self.summary_lines[-12:]
        kept = self.messages[cut:]
        kept[0] = {
            "role": "user",
            "content": "Earlier in this session:\n- "
            + "\n- ".join(self.summary_lines)
            + "\n\n"
            + kept[0]["content"],
        }
        self.messages = kept
        self.folds += 1
        return True


def summarise(messages: Sequence[Message]) -> list[str]:
    """Deterministic extractive summary: what the learner said and what the tools recorded."""
    lines: list[str] = []
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            if m["role"] == "user":
                said = content.split("\n\n")[-1]
                lines.append(f"Learner said: {said[:120]}")
            continue
        for block in content:
            if block.get("type") == "tool_result":
                try:
                    payload = json.loads(block["content"])
                except (TypeError, json.JSONDecodeError):
                    continue
                if "correct" in payload:
                    verdict = "right" if payload["correct"] else "wrong"
                    lines.append(f"{payload.get('question_id')} answered {verdict}")
                elif "decision" in payload:
                    lines.append(f"memory {payload['decision']}")
    return lines

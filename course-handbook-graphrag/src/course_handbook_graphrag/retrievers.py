"""Three retrievers with the same passage budget k.

* `FlatBM25`: the usual RAG baseline, top k passages for the question.
* `IterativeBM25`: IRCoT-style. Each round mines module codes and staff names from what it has
  retrieved so far and searches again for them, for up to three rounds.
* `GraphRetriever`: links the question's entities into the knowledge graph, walks the planned
  relation path, and returns the passages behind every edge and node it used; any budget left goes
  to BM25.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

from .bm25 import BM25
from .corpus import Passage
from .extraction import extract_all
from .graph import FactTable
from .planner import Plan
from .reader import PERSON_RELATIONS
from .text import module_codes, staff_mentions


@dataclass
class Retrieval:
    passages: list[Passage]
    ms: float
    notes: list[str] = field(default_factory=list)

    @property
    def ids(self) -> list[str]:
        return [p.pid for p in self.passages]


class Retriever(Protocol):
    name: str

    def retrieve(self, question: str, plan: Plan, k: int) -> Retrieval: ...


class FlatBM25:
    name = "flat-bm25"

    def __init__(self, index: BM25) -> None:
        self.index = index

    def retrieve(self, question: str, plan: Plan, k: int) -> Retrieval:
        t0 = time.perf_counter()
        hits = [p for p, _ in self.index.search(question, k)]
        return Retrieval(hits, (time.perf_counter() - t0) * 1000)


class IterativeBM25:
    """Retrieve, mine new entity mentions from the results, search for those; up to three rounds."""

    name = "iterative-bm25"
    rounds = 3

    def __init__(self, index: BM25) -> None:
        self.index = index

    def retrieve(self, question: str, plan: Plan, k: int) -> Retrieval:
        t0 = time.perf_counter()
        chosen = [p for p, _ in self.index.search(question, max(2, k // 2))]
        seen = set(module_codes(question))
        fresh = list(chosen)
        notes = []
        for _ in range(self.rounds - 1):
            terms = []
            for p in fresh:
                terms += [c for c in module_codes(p.text) if c not in seen]
                terms += [" ".join(x for x in m if x) for m in staff_mentions(p.text)]
            terms = [t for t in dict.fromkeys(terms) if t not in seen]
            if not terms or len(chosen) >= k:
                break
            seen.update(terms)
            notes.append("re-query: " + " | ".join(terms))
            fresh = []
            for term in terms:
                if len(chosen) >= k:
                    break
                hit = self.index.search(term, 1, exclude={c.pid for c in chosen})
                if hit:
                    fresh.append(hit[0][0])
                    chosen.append(hit[0][0])
        if len(chosen) < k:
            chosen += [
                p for p, _ in self.index.search(question, k, exclude={c.pid for c in chosen})
            ][: k - len(chosen)]
        return Retrieval(chosen[:k], (time.perf_counter() - t0) * 1000, notes)


class GraphRetriever:
    name = "graph"

    def __init__(self, passages: list[Passage], index: BM25) -> None:
        self.passages = {p.pid: p for p in passages}
        self.index = index
        self.graph = FactTable.build(extract_all(passages), passages)

    def walk(self, plan: Plan) -> tuple[list[str], list[str]]:
        """Passage ids along the planned path from each start entity, and a readable trace."""
        pids: list[str] = []
        trace: list[str] = []
        starts = plan.start if plan.kind != "unknown" else plan.start[:1]
        for start in starts:
            if start in self.graph.homes:
                pids.append(self.graph.homes[start])
            if plan.kind == "compare":
                continue
            frontier = [start]
            for relation in plan.path:
                nxt = []
                for node in frontier:
                    subject = f"level:{node}" if relation == "pass_mark" else node
                    for f in self.graph.get(subject, relation):
                        pids.append(f.pid)
                        obj = f.obj
                        if relation in PERSON_RELATIONS:
                            obj = self.graph.resolve_person(obj) or obj
                        if obj in self.graph.homes:
                            pids.append(self.graph.homes[obj])
                        trace.append(f"{node} --{relation}--> {obj}")
                        nxt.append(obj)
                frontier = nxt[:3]  # beam: never fan out past three nodes per hop
                if not frontier:
                    break
        return list(dict.fromkeys(pids)), trace

    def retrieve(self, question: str, plan: Plan, k: int) -> Retrieval:
        t0 = time.perf_counter()
        pids, trace = self.walk(plan)
        chosen = [self.passages[p] for p in pids[:k]]
        if len(chosen) < k:
            chosen += [p for p, _ in self.index.search(question, k, exclude=set(pids))][
                : k - len(chosen)
            ]
        return Retrieval(chosen, (time.perf_counter() - t0) * 1000, trace)

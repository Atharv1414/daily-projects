"""Answering a question from the wording, with citations, a clarifying question, or a refusal."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from .chunking import Chunk, clause_chunks, window_chunks
from .corpus import VERSIONS, Clause, in_force, version
from .retrieval import Hit, Retriever
from .temporal import find_loss_date
from .text import expand, quantities, sentences, tokens

Kind = Literal["answer", "clarify", "refuse"]


@dataclass
class Answer:
    kind: Kind
    text: str
    citations: list[str] = field(default_factory=list)
    version: str | None = None
    loss_date: date | None = None
    hits: list[Hit] = field(default_factory=list)
    evidence: float = 0.0


@dataclass(frozen=True)
class Settings:
    """What makes one system different from another in the evaluation."""

    name: str = "point-in-time hybrid"
    chunking: Literal["clause", "window"] = "clause"
    mode: Literal["bm25", "dense", "hybrid"] = "hybrid"
    temporal: bool = True
    abstain: bool = True
    evidence_threshold: float = 3.9
    k: int = 5
    rerank: int = 3


def evidence(query: str, chunk: Chunk, idf: dict[str, float]) -> float:
    """How much specific vocabulary the question shares with a chunk: the summed IDF of the
    query terms (after
    glossary expansion) that the chunk contains. Unlike a share of matched words it does not
    punish long,
    chatty questions, which is what sank the first version of the refusal rule (see
    docs/ARCHITECTURE.md)."""
    have = set(tokens(chunk.text))
    return float(sum(idf.get(t, 0.0) for t in set(tokens(query)) & have))


def sentence_score(question: str, sentence: str) -> float:
    """Words shared with the question, plus a bonus for stating an amount: almost every question
    asked of a
    policy wording is 'how much', 'how many' or 'how long'."""
    return len(set(tokens(question)) & set(tokens(sentence))) + (
        3.0 if quantities(sentence) else 0.0
    )


def best_sentence(question: str, text: str) -> str:
    """The sentence of a clause that best answers the question; earlier sentences win ties."""
    options = sentences(text) or [text]
    return max(options, key=lambda s: (sentence_score(question, s), -options.index(s)))


class PolicyQA:
    def __init__(self, clauses: list[Clause], settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        chunks = (
            clause_chunks(clauses) if self.settings.chunking == "clause" else window_chunks(clauses)
        )
        self.retriever = Retriever(chunks, self.settings.mode)
        self.clauses = {c.cid: c for c in clauses}

    def ask(self, question: str) -> Answer:
        s = self.settings
        found = find_loss_date(question) if s.temporal else None
        edition = None
        if found:
            edition = in_force(found.day)
            if edition is None:
                first = VERSIONS[0]
                return Answer(
                    "refuse",
                    f"No Larkspur wording was in force on {found.day:%-d %B %Y}; the first edition "
                    f"({first.code}) applies from {first.effective_from:%-d %B %Y}.",
                    loss_date=found.day,
                )

        # The date picks the edition; left in the query it would only add noise to word matching.
        query = question.replace(found.text, " ") if found else question
        if s.temporal or s.abstain:
            query = expand(query)
        hits = self.retriever.search(query, s.k, edition.code if edition else None)
        if not hits:
            return Answer(
                "refuse", "Nothing in the wording matched.", loss_date=found.day if found else None
            )
        cover = max(evidence(query, h.chunk, self.retriever.bm25.idf) for h in hits[:2])
        if s.abstain and cover < s.evidence_threshold:
            return Answer(
                "refuse",
                "The policy wording doesn't cover this, so I can't answer it from the wording. "
                "Please check with the claims team.",
                hits=hits,
                evidence=cover,
            )

        if edition or not s.temporal:
            top = self._read(query, hits)
            sentence = best_sentence(query, self._body(top))
            when = (
                f" (wording {top.version}, for losses from {version(top.version).period})"
                if s.temporal
                else ""
            )
            return Answer(
                "answer",
                f"{sentence}{when} [{top.primary}]",
                [top.primary],
                top.version,
                found.day if found else None,
                hits,
                cover,
            )
        return self._without_date(query, hits, cover)

    def _read(self, query: str, hits: list[Hit]) -> Chunk:
        """Reader re-rank: of the top few chunks, take the one whose best sentence answers
        best. This stops a short
        clause that merely mentions the right words (the voluntary excess clause names
        'escape of water') beating
        the clause that states the amount."""
        top = hits[: self.settings.rerank]
        return max(
            top,
            key=lambda h: (
                sentence_score(query, best_sentence(query, self._body(h.chunk))),
                -h.rank,
            ),
        ).chunk

    def _body(self, chunk: Chunk) -> str:
        """Clause text without the section and title prefix, so a heading is never offered
        as the answer."""
        clause = self.clauses.get(chunk.id)
        return clause.text if clause else chunk.text

    def _without_date(self, question: str, hits: list[Hit], cover: float) -> Answer:
        """No date given: answer if every edition says the same; otherwise show what each
        edition says and ask."""
        per_version: list[tuple[str, Chunk, str]] = []
        for v in VERSIONS:
            if self.retriever.search(question, 1, v.code):
                top = self._read(
                    question, self.retriever.search(question, self.settings.rerank, v.code)
                )
                per_version.append((v.code, top, best_sentence(question, self._body(top))))
        said = {tuple(quantities(sentence)) or (sentence,) for _, _, sentence in per_version}
        latest_code, latest, sentence = per_version[-1]
        if len(said) == 1:
            return Answer(
                "answer",
                f"{sentence} This has been the same in every edition since "
                f"{VERSIONS[0].effective_from:%B %Y}. [{latest.primary}]",
                [latest.primary],
                latest_code,
                None,
                hits,
                cover,
            )
        lines = [
            f"- Losses from {version(code).period}: {s} [{chunk.primary}]"
            for code, chunk, s in per_version
        ]
        return Answer(
            "clarify",
            "It depends on when the loss happened. What was the date of loss?\n" + "\n".join(lines),
            [chunk.primary for _, chunk, _ in per_version],
            None,
            None,
            hits,
            cover,
        )

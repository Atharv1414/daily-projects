"""Finding a tool from a description of the job: BM25 over the name, description and arguments."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from .catalogue import Tool

_STOP_WORDS = (
    "a an and any are at be by for from has have how i in is it its of on or our that "
    "the their this to up was we what when whether which who with you need want tool can "
    "do does me my s"
)
STOP = frozenset(_STOP_WORDS.split())

# What engineers say, and the words the catalogue uses for it. This list was written first and then
# adjusted on the development questions. The held-out questions were never used to change it.
JARGON: dict[str, str] = {
    "ont": "optical terminal",
    "box": "terminal",
    "light": "received power dbm optical",
    "neighbours": "port terminals offline",
    "radius": "authentication server",
    "login": "session authentication",
    "logged": "session",
    "ips": "address pool",
    "ip": "address",
    "ddos": "traffic flood attack",
    "flood": "attack traffic",
    "revert": "rollback undo change",
    "undo": "roll back",
    "mains": "power supply",
    "electricity": "mains power supply",
    "reboot": "restart",
    "truck": "engineer visit field crew",
    "technician": "engineer visit",
    "appointment": "visit slots",
    "bill": "account balance overdue billing invoice",
    "unpaid": "overdue account",
    "wifi": "wireless",
    "wi": "wireless",
    "hub": "router",
    "lookups": "name resolver",
    "dns": "name resolver",
    "vulnerable": "telecare medical priority",
    "uplink": "site core link",
    "dig": "fibre damaged street crew",
    "supplier": "partner wholesale",
    "carrier": "wholesale partner",
    "text": "message",
    "tier": "package profile speed",
    "cert": "certificate",
}


def stem(word: str) -> str:
    """Enough to join plurals and verb endings. Names of things stay whole."""
    for ending in ("ing", "ies", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)] + ("y" if ending == "ies" else "")
    return word


def words(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


@dataclass(frozen=True)
class Weights:
    name: float = 2.5
    description: float = 1.0
    parameters: float = 0.6
    jargon: float = 0.0
    """Off. It looked excellent on the development questions and did nothing on the others."""
    k1: float = 1.2
    b: float = 0.4


PLAIN = Weights(name=1.0, parameters=1.0, b=0.75)
"""One bag of words with ordinary BM25 settings."""


@dataclass
class ToolIndex:
    tools: Iterable[Tool]
    weights: Weights = field(default_factory=Weights)

    def __post_init__(self) -> None:
        self.tools = tuple(self.tools)
        w = self.weights
        self._fields: list[list[tuple[float, Counter[str], int]]] = []
        for tool in self.tools:
            parts = [
                (w.name, words(tool.name.replace("_", " "))),
                (w.description, words(tool.description)),
                (w.parameters, words(" ".join(p.name.replace("_", " ") for p in tool.parameters))),
            ]
            self._fields.append([(weight, Counter(ws), len(ws)) for weight, ws in parts])
        count = max(1, len(self._fields))
        self._average = [max(1e-9, sum(f[i][2] for f in self._fields) / count) for i in range(3)]
        seen: Counter[str] = Counter()
        for fields in self._fields:
            seen.update({term for _, counts, _ in fields for term in counts})
        self._rarity = {t: math.log(1 + (count - n + 0.5) / (n + 0.5)) for t, n in seen.items()}

    def terms(self, query: str) -> dict[str, float]:
        """The query's words at full weight and what the jargon stands for at less."""
        terms: dict[str, float] = {}
        for raw in re.findall(r"[a-z0-9]+", query.lower()):
            if raw not in STOP:
                terms[stem(raw)] = 1.0
            if self.weights.jargon and raw in JARGON:
                for extra in words(JARGON[raw]):
                    terms.setdefault(extra, self.weights.jargon)
        return terms

    def search(self, query: str, limit: int = 5) -> list[tuple[Tool, float]]:
        w = self.weights
        terms = self.terms(query)
        scored = []
        for tool, fields in zip(self.tools, self._fields, strict=True):
            score = 0.0
            for term, importance in terms.items():
                # The fields are added up before the curve flattens them, so a word that appears in
                # both the name and the description is not counted as two separate finds.
                frequency = sum(
                    weight * counts[term] / (1 - w.b + w.b * length / self._average[i])
                    for i, (weight, counts, length) in enumerate(fields)
                )
                if frequency:
                    rarity = self._rarity[term]
                    score += importance * rarity * frequency * (w.k1 + 1) / (frequency + w.k1)
            if score > 0:
                scored.append((tool, score))
        # The name settles a tie, so the same question always gives the same answer.
        scored.sort(key=lambda s: (-s[1], s[0].name))
        return scored[:limit]

"""Checks that an answer's citations are real, from the right edition, and actually contain its
numbers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .corpus import Clause
from .text import quantities

CITATION = re.compile(r"\[([A-Z]+-[A-Z]+-\d{4}§\d+\.\d+)\]")


@dataclass(frozen=True)
class CitationReport:
    cited: tuple[str, ...]
    unknown: tuple[str, ...]
    wrong_version: tuple[str, ...]
    ungrounded: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return bool(self.cited) and not (self.unknown or self.wrong_version or self.ungrounded)


def check(
    text: str, clauses: dict[str, Clause], expected_version: str | None = None
) -> CitationReport:
    """``ungrounded`` lists amounts in the answer that none of the cited clauses state."""
    cited = tuple(dict.fromkeys(CITATION.findall(text)))
    unknown = tuple(c for c in cited if c not in clauses)
    known = [clauses[c] for c in cited if c in clauses]
    wrong = tuple(c.cid for c in known if expected_version and c.version != expected_version)
    stated = {q for c in known for q in quantities(c.text)}
    body = CITATION.sub("", text)
    ungrounded = tuple(q for q in dict.fromkeys(quantities(body)) if q not in stated)
    return CitationReport(cited, unknown, wrong, ungrounded)

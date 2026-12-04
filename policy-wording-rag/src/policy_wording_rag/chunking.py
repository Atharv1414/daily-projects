"""Two ways to cut the wording into retrievable chunks.

* ``clause_chunks``: one chunk per numbered clause, prefixed with its section and title. Citations
map one-to-one.
* ``window_chunks``: the common default, fixed windows of words with overlap, which ignores clause
boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass

from .corpus import Clause


@dataclass(frozen=True)
class Chunk:
    id: str
    version: str
    text: str
    clauses: tuple[
        str, ...
    ]  # citation keys of the clauses this chunk contains, in whole or in part

    @property
    def primary(self) -> str:
        return self.clauses[0]


def clause_chunks(clauses: list[Clause]) -> list[Chunk]:
    # The title is repeated: a cheap form of field boosting, because titles are the most
    # precise words in a clause.
    return [
        Chunk(c.cid, c.version, f"{c.section}. {c.title}. {c.title}. {c.text}", (c.cid,))
        for c in clauses
    ]


def window_chunks(clauses: list[Clause], size: int = 60, overlap: int = 20) -> list[Chunk]:
    """Fixed windows over each version's running text. A window records every clause it touches."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be at least 0 and smaller than size")
    chunks: list[Chunk] = []
    versions = dict.fromkeys(c.version for c in clauses)
    for version in versions:
        words: list[tuple[str, str]] = []
        for c in (c for c in clauses if c.version == version):
            words += [(w, c.cid) for w in f"{c.title}. {c.text}".split()]
        start = 0
        n = 0
        while start < len(words):
            window = words[start : start + size]
            owners = tuple(dict.fromkeys(cid for _, cid in window))
            chunks.append(Chunk(f"{version}#w{n}", version, " ".join(w for w, _ in window), owners))
            n += 1
            if start + size >= len(words):
                break
            start += size - overlap
    return chunks

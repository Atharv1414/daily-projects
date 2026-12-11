"""A word-level tokenizer. The text is already split on spaces; numbers are kept whole because the only
number a reply needs is the gas emergency line, which is a fixed string."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

PAD, BOS, SEP, EOS, UNK = "<pad>", "<bos>", "<sep>", "<eos>", "<unk>"
SPECIALS = (PAD, BOS, SEP, EOS, UNK)


@dataclass
class Tokenizer:
    vocab: list[str]

    def __post_init__(self) -> None:
        self.index = {w: i for i, w in enumerate(self.vocab)}

    @classmethod
    def fit(cls, texts: Iterable[str], min_count: int = 1) -> Tokenizer:
        counts = Counter(w for t in texts for w in t.split())
        words = sorted(w for w, c in counts.items() if c >= min_count and w not in SPECIALS)
        return cls([*SPECIALS, *words])

    @property
    def pad(self) -> int:
        return self.index[PAD]

    @property
    def bos(self) -> int:
        return self.index[BOS]

    @property
    def sep(self) -> int:
        return self.index[SEP]

    @property
    def eos(self) -> int:
        return self.index[EOS]

    @property
    def unk(self) -> int:
        return self.index[UNK]

    def __len__(self) -> int:
        return len(self.vocab)

    def encode(self, text: str) -> list[int]:
        return [self.index.get(w, self.unk) for w in text.split()]

    def decode(self, ids: Iterable[int]) -> str:
        words = []
        for i in ids:
            if i == self.eos:
                break
            if i in (self.pad, self.bos, self.sep):
                continue
            words.append(self.vocab[i])
        return " ".join(words)

    def pair(self, prompt: str, reply: str | None = None) -> tuple[list[int], int]:
        """``<bos> prompt <sep> reply <eos>``; returns the ids and where the reply starts."""
        ids = [self.bos, *self.encode(prompt), self.sep]
        start = len(ids)
        if reply is not None:
            ids += [*self.encode(reply), self.eos]
        return ids, start

    def unknown_rate(self, text: str) -> float:
        ids = self.encode(text)
        return sum(i == self.unk for i in ids) / max(1, len(ids))

    def to_json(self) -> str:
        return json.dumps(self.vocab)

    @classmethod
    def from_json(cls, text: str) -> Tokenizer:
        return cls(json.loads(text))

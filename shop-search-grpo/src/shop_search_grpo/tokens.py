"""Words in, filter tokens out. Numbers are spelled in digits so that any price can be copied."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from .filters import DIGITS, TOKENS

PAD, UNKNOWN, GO, END = "<pad>", "<unk>", "<go>", "<end>"
MAX_LENGTH = 40


def split(text: str) -> list[str]:
    """Lower-case words, with each number broken into digits."""
    out: list[str] = []
    for word in text.lower().replace("£", " ").replace(",", " ").split():
        if word.isdigit():
            out += list(word)
        else:
            out.append(word)
    return out


class Vocabulary:
    """Special tokens, then the filter language, then words from the search log."""

    def __init__(self, words: Iterable[str]) -> None:
        fixed = [PAD, UNKNOWN, GO, END, *TOKENS]
        self.names = [*fixed, *(w for w in words if w not in set(fixed))]
        self.index = {name: i for i, name in enumerate(self.names)}

    @classmethod
    def from_log(cls, texts: Iterable[str], least: int = 3) -> Vocabulary:
        counts = Counter(w for text in texts for w in split(text) if w not in DIGITS)
        return cls(sorted(w for w, n in counts.items() if n >= least))

    def __len__(self) -> int:
        return len(self.names)

    def prompt(self, text: str) -> list[int]:
        unknown = self.index[UNKNOWN]
        room = MAX_LENGTH - 14  # leaves space for the longest program
        # The names of filter tokens are not words a shopper can type to steer the model.
        ids = [
            unknown
            if (w in TOKENS and w not in DIGITS and ":" in w)
            else self.index.get(w, unknown)
            for w in split(text)
        ]
        return [*ids[:room], self.index[GO]]

    def program(self, tokens: list[str]) -> list[int]:
        return [*(self.index[t] for t in tokens), self.index[END]]

    def decode(self, ids: Iterable[int]) -> list[str]:
        out = []
        for i in ids:
            if self.names[i] == END:
                break
            out.append(self.names[i])
        return out

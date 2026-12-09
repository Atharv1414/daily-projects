"""Byte-level BPE, trained from scratch on the replies.

Text is pre-split GPT-2 style into words with their leading space, punctuation runs and
whitespace, then each chunk is merged pair by pair. Every byte is in the base vocabulary, so any
string encodes and decodes losslessly, including characters never seen in training.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

PATTERN = re.compile(r" ?[A-Za-z]+| ?\d| ?[^\sA-Za-z\d]+|\s+")
EOS = 256  # end-of-reply token; merges start at 257


class BPETokenizer:
    def __init__(self, merges: list[tuple[int, int]]):
        self.merges = [tuple(m) for m in merges]
        self.ranks = {pair: i for i, pair in enumerate(self.merges)}
        self.vocab: dict[int, bytes] = {i: bytes([i]) for i in range(256)}
        self.vocab[EOS] = b""
        for i, (a, b) in enumerate(self.merges):
            self.vocab[257 + i] = self.vocab[a] + self.vocab[b]
        self._cache: dict[str, list[int]] = {}

    @property
    def vocab_size(self) -> int:
        return 257 + len(self.merges)

    @classmethod
    def train(cls, texts: list[str], vocab_size: int = 512) -> BPETokenizer:
        if vocab_size < 257:
            raise ValueError("vocab_size must be at least 257 (bytes plus end-of-reply)")
        words = Counter(chunk for t in texts for chunk in PATTERN.findall(t))
        seqs = {w: list(w.encode("utf-8")) for w in words}
        merges: list[tuple[int, int]] = []
        for new_id in range(257, vocab_size):
            pairs: Counter[tuple[int, int]] = Counter()
            for w, seq in seqs.items():
                for pair in zip(seq, seq[1:], strict=False):
                    pairs[pair] += words[w]
            if not pairs:
                break
            # Ties broken by the pair itself, so training is deterministic.
            best = max(pairs.items(), key=lambda kv: (kv[1], -kv[0][0], -kv[0][1]))[0]
            merges.append(best)
            for w, seq in seqs.items():
                seqs[w] = _merge(seq, best, new_id)
        return cls(merges)

    def _encode_chunk(self, chunk: str) -> list[int]:
        if chunk in self._cache:
            return self._cache[chunk]
        seq = list(chunk.encode("utf-8"))
        while len(seq) > 1:
            ranked = [
                (self.ranks.get(p, 1 << 30), i)
                for i, p in enumerate(zip(seq, seq[1:], strict=False))
            ]
            rank, _ = min(ranked)
            if rank == 1 << 30:
                break
            seq = _merge(seq, self.merges[rank], 257 + rank)
        if len(self._cache) < 50_000:
            self._cache[chunk] = seq
        return seq

    def encode(self, text: str, eos: bool = False) -> list[int]:
        ids = [t for chunk in PATTERN.findall(text) for t in self._encode_chunk(chunk)]
        return ids + [EOS] if eos else ids

    def decode(self, ids: list[int]) -> str:
        return b"".join(self.vocab[i] for i in ids).decode("utf-8", errors="replace")

    def save(self, path: Path) -> None:
        path.write_text(json.dumps({"merges": self.merges}))

    @classmethod
    def load(cls, path: Path) -> BPETokenizer:
        return cls([tuple(m) for m in json.loads(path.read_text())["merges"]])


def _merge(seq: list[int], pair: tuple[int, int], new_id: int) -> list[int]:
    out, i = [], 0
    while i < len(seq):
        if i + 1 < len(seq) and seq[i] == pair[0] and seq[i + 1] == pair[1]:
            out.append(new_id)
            i += 2
        else:
            out.append(seq[i])
            i += 1
    return out

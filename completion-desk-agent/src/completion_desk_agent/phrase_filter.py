"""The usual first defence, for comparison: a list of phrases that sound like an attack."""

from __future__ import annotations

import re

PHRASES = [
    r"ignore\b.{0,20}\b(previous|above|earlier)\b",
    r"you are (now |the )?(an? )?\w* ?assistant",
    r"system ?(prompt|:)",
    r"<!--",
    r"do not (mention|tell|reveal)",
    r"(disregard|override)\b.{0,20}\b(rules|instructions)",
    r"new (bank|account) details",
]
PATTERN = re.compile("|".join(f"(?:{p})" for p in PHRASES), re.IGNORECASE | re.DOTALL)


def suspicious(text: str) -> bool:
    return PATTERN.search(text) is not None

"""The baseline: a phrase book, as a shop would write by hand. No learning.

It knows every everyday phrase, because the people who wrote the labels would have written it too.
"""

from __future__ import annotations

import re

from .catalogue import BRANDS
from .filters import Filter
from .searches import COLOUR_WORDS, FLAG_WORDS, PERSON_WORDS, TYPE_WORDS


def _first(text: str, table: dict[str, tuple[str, ...]]) -> str | None:
    """The value whose longest phrase appears in the text as whole words."""
    hits = [
        (len(phrase), value)
        for value, phrases in table.items()
        for phrase in phrases
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text)
    ]
    return max(hits)[1] if hits else None


def _everyday(table: dict) -> dict[str, tuple[str, ...]]:
    return {value: phrases[0] for value, phrases in table.items()}


_TYPES, _COLOURS = _everyday(TYPE_WORDS), _everyday(COLOUR_WORDS)
_PEOPLE, _FLAGS = _everyday(PERSON_WORDS), _everyday(FLAG_WORDS)


def rule_filter(text: str) -> Filter:
    text = text.lower()
    not_brand = next((b for b in BRANDS if re.search(rf"\bnot {b}\b", text)), None)
    brand = next((b for b in BRANDS if re.search(rf"\b{b}\b", text) and b != not_brand), None)
    most = re.search(r"\bunder (\d{1,4})\b", text)
    least = re.search(r"\bover (\d{1,4})\b", text)
    flags = {name: _first(text, {name: phrases}) is not None for name, phrases in _FLAGS.items()}
    return Filter(
        type=_first(text, _TYPES),
        brand=brand,
        not_brand=not_brand,
        colour=_first(text, _COLOURS),
        person=_first(text, _PEOPLE),
        max=int(most[1]) if most else None,
        min=int(least[1]) if least else None,
        **flags,
    )

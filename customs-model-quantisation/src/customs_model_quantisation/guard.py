"""A plain check that the goods are ones the model has met.

A model can only choose among the goods it was trained on, and it is often sure of itself when shown
something else. Its confidence cannot be used to notice that, so this looks for a product
name instead.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .tariff import GOODS

LIKENESS = 0.79
"""How alike two words must be. Low enough to forgive one typo in a five-letter word."""

NAMES: tuple[tuple[str, ...], ...] = tuple(
    sorted({tuple(re.findall(r"[a-z]+", name)) for goods in GOODS for name in goods.names})
)


def _alike(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1:
        return False
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= LIKENESS


def names_known_goods(text: str) -> bool:
    """True when every word of some product name is in the text, in order, give or take a typo."""
    words = re.findall(r"[a-z]+", text.lower())
    return any(
        all(_alike(word, want) for word, want in zip(words[i:], name, strict=False))
        for name in NAMES
        for i in range(len(words) - len(name) + 1)
    )


OTHER_GOODS = (
    "assorted garden tools",
    "12x hammer steel handle made in china",
    "ceramic floor tiles 60x60 origin spain",
    "lawn mower petrol made in germany",
    "leather sofa brown origin italy",
    "cotton yarn 5kg cones india",
    "wooden pallets used",
    "plastic pipe fittings coo cn",
    "frozen prawns 2kg vietnam origin",
    "steel bolts m8 zinc plated",
    "office paper a4 made in portugal",
    "printed books hardback coo in",
    "olive oil 5l tin origin spain",
    "leather belts mens black",
    "wool blanket grey made in turkey",
    "silk scarf ladies made in italy",
    "glass vases blue poland origin",
    "electric kettle 1.7l coo cn",
    "led light bulbs e27",
    "car tyres 205/55 origin france",
    "cosmetic face cream 50ml made in france",
    "dog food 10kg sack",
    "cocoa beans 60kg sack kenya origin",
    "tablet stand metal made in china",
    "umbrella black polyester",
    "cotton socks mens 5 pack turkey",
    "ladies gloves leather coo it",
    "guitar acoustic oak made in spain",
    "paper napkins printed",
    "swimming goggles kids coo vn",
)
"""Lines for goods that are not in the tariff list, for measuring the check."""

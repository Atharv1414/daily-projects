"""The little language the model writes, and what it means.

A program is a list of clauses in any order, for example ``type:boots -brand:kestrel max 8 0``.
Different programs can mean the same thing, which is why results are compared and not text.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np

from .catalogue import BRANDS, COLOURS, PEOPLE, TYPES, Catalogue

DIGITS = tuple("0123456789")
CHEAPEST = 10
WELL_RATED = 4.3
FLAGS = ("waterproof", "light", "rated", "cheapest")
TOKENS = (
    *(f"type:{t}" for t in TYPES),
    *(f"brand:{b}" for b in BRANDS),
    *(f"-brand:{b}" for b in BRANDS),
    *(f"colour:{c}" for c in COLOURS),
    *(f"for:{p}" for p in PEOPLE),
    *FLAGS,
    "max",
    "min",
    *DIGITS,
)


class FilterError(ValueError):
    """The program is not well formed."""


@dataclass(frozen=True)
class Filter:
    """What the shopper asked for. ``None`` and ``False`` mean they did not say."""

    type: str | None = None
    brand: str | None = None
    not_brand: str | None = None
    colour: str | None = None
    person: str | None = None
    max: int | None = None
    min: int | None = None
    waterproof: bool = False
    light: bool = False
    rated: bool = False
    cheapest: bool = False

    def clauses(self) -> list[str]:
        """Which parts are set, by name."""
        return [f.name for f in fields(self) if getattr(self, f.name) not in (None, False)]

    def to_tokens(self) -> list[str]:
        out = []
        for prefix, value in (
            ("type:", self.type),
            ("brand:", self.brand),
            ("-brand:", self.not_brand),
            ("colour:", self.colour),
            ("for:", self.person),
        ):
            if value is not None:
                out.append(prefix + value)
        for name, number in (("max", self.max), ("min", self.min)):
            if number is not None:
                out += [name, *str(number)]
        return out + [name for name in FLAGS if getattr(self, name)]


_PREFIX = {
    "type": "type",
    "brand": "brand",
    "-brand": "not_brand",
    "colour": "colour",
    "for": "person",
}


def parse(tokens: list[str]) -> Filter:
    """Reads a program strictly: repeats, bare numbers and empty programs are errors."""
    found: dict[str, object] = {}

    def put(name: str, value: object) -> None:
        if name in found:
            raise FilterError(f"{name} is given twice")
        found[name] = value

    i = 0
    while i < len(tokens):
        token = tokens[i]
        i += 1
        if token in ("max", "min"):
            start = i
            while i < len(tokens) and tokens[i] in DIGITS:
                i += 1
            digits = "".join(tokens[start:i])
            if not 1 <= len(digits) <= 4 or digits[0] == "0":
                raise FilterError(f"{token} needs a number")
            put(token, int(digits))
        elif token in FLAGS:
            put(token, True)
        elif token in TOKENS and ":" in token:
            prefix, value = token.split(":", 1)
            put(_PREFIX[prefix], value)
        else:
            raise FilterError(f"unexpected {token!r}")
    if not found:
        raise FilterError("the program is empty")
    return Filter(**found)  # type: ignore[arg-type]


def run(query: Filter, shop: Catalogue) -> np.ndarray:
    """Which products match, as true or false for each."""
    keep = np.ones(len(shop), dtype=bool)
    if query.type:
        keep &= shop.type == TYPES.index(query.type)
    if query.brand:
        keep &= shop.brand == BRANDS.index(query.brand)
    if query.not_brand:
        keep &= shop.brand != BRANDS.index(query.not_brand)
    if query.colour:
        keep &= shop.colour == COLOURS.index(query.colour)
    if query.person:
        keep &= shop.person == PEOPLE.index(query.person)
    if query.max is not None:
        keep &= shop.price <= query.max
    if query.min is not None:
        keep &= shop.price >= query.min
    if query.waterproof:
        keep &= shop.waterproof
    if query.light:
        keep &= shop.light
    if query.rated:
        keep &= shop.rating >= WELL_RATED
    if query.cheapest and keep.sum() > CHEAPEST:
        ids = np.flatnonzero(keep)
        first = ids[np.argsort(shop.price[ids], kind="stable")[:CHEAPEST]]
        keep = np.zeros(len(shop), dtype=bool)
        keep[first] = True
    return keep

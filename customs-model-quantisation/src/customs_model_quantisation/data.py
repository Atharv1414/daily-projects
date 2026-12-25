"""Seeded invoice lines with the mess that real ones have: typos, short forms and red herrings."""

from __future__ import annotations

import string
from dataclasses import dataclass

import numpy as np

from .tariff import COUNTRIES, GOODS, NATURAL_WORDS, NO_ORIGIN

COLOURS = ("navy", "black", "white", "red", "green", "beige", "grey", "blue")
WEARERS = {"men": ("mens", "men's", "gents", "male"), "women": ("womens", "women's", "ladies")}
BRANDS = ("aldora", "fenwick", "kestrel", "marlo", "ostrava", "pellin", "tamsin", "vero")
NEW_BRANDS = ("quillon", "zephra", "brackley", "ottoline", "junova", "wexcombe")
HERRINGS = (
    "in cardboard gift box",
    "with cotton dust bag",
    "leather look label",
    "plastic hanger incl",
    "wooden crate",
    "italian style",
    "french design",
    "shipped via germany",
    "consolidated in poland",
    "steel strapping",
)


@dataclass(frozen=True)
class Line:
    """An invoice line and what the declaration should say."""

    text: str
    code: str
    origin: str

    @property
    def answer(self) -> str:
        return self.code + self.origin


@dataclass(frozen=True)
class Mess:
    """How untidy the lines are."""

    typo_rate: float = 0.05
    herring_rate: float = 0.35
    brands: tuple[str, ...] = BRANDS


TIDY = Mess()
MESSY = Mess(typo_rate=0.14, herring_rate=0.6, brands=NEW_BRANDS)
"""Harder than anything in training: more typos, more red herrings and brand names never seen."""

MAX_TEXT = 72

CODE_WORDS: dict[str, str] = {
    code: f"{goods.names[0]} ({facts.replace('/', ', ')})" if facts != "any" else goods.names[0]
    for goods in reversed(GOODS)
    for facts, code in goods.codes.items()
}
"""A plain description of each code, for people."""


def _pick(rng: np.random.Generator, options: tuple[str, ...]) -> str:
    return options[int(rng.integers(len(options)))]


def _typo(rng: np.random.Generator, word: str) -> str:
    """Swap, drop, double or replace one letter. Short words and numbers are left alone."""
    if len(word) < 4 or not word.isalpha():
        return word
    i = int(rng.integers(1, len(word) - 1))
    kind = int(rng.integers(4))
    if kind == 0:
        return word[:i] + word[i + 1] + word[i] + word[i + 2 :]
    if kind == 1:
        return word[:i] + word[i + 1 :]
    if kind == 2:
        return word[:i] + word[i] + word[i:]
    return word[:i] + _pick(rng, tuple(string.ascii_lowercase)) + word[i + 1 :]


def _facts(rng: np.random.Generator, facts: str) -> list[str]:
    """Words for the facts that decide the code."""
    words: list[str] = []
    for fact in facts.split("/"):
        if fact in NATURAL_WORDS:
            words.append(_pick(rng, NATURAL_WORDS[fact]))
        elif fact in WEARERS:
            words.append(_pick(rng, WEARERS[fact]))
        elif fact == "printed":
            words.append(_pick(rng, ("printed", "floral print")))
        elif fact in ("green", "roasted", "black"):
            words.append(fact)
        elif fact.endswith("decaf"):
            words += [fact.split()[0], _pick(rng, ("decaf", "decaffeinated"))]
        elif fact == "small":
            words.append(f"{_pick(rng, ('100', '125', '250', '500'))}g packs")
        elif fact == "bulk":
            words.append(f"{int(rng.integers(5, 40))}kg sack")
        elif fact == "bottle":
            words.append(_pick(rng, ("75cl", "750ml", "1.5l")))
        elif fact == "box":
            words.append(f"{_pick(rng, ('3', '5', '10'))}l bag in box")
        elif fact == "keg":
            words.append(f"{int(rng.integers(20, 60))}l keg")
    return words


def make_line(rng: np.random.Generator, mess: Mess = TIDY) -> Line:
    goods = GOODS[int(rng.integers(len(GOODS)))]
    facts = _pick(rng, tuple(goods.codes))
    parts = [*_facts(rng, facts), _pick(rng, goods.names)]
    if rng.random() < 0.3:
        parts = [parts[-1], *parts[:-1]]
    if rng.random() < 0.4:
        parts.insert(0, _pick(rng, mess.brands))
    if rng.random() < 0.35:
        parts.append(_pick(rng, COLOURS))
    if rng.random() < 0.5:
        parts.insert(0, f"{int(rng.integers(1, 400))}{_pick(rng, ('x', ' pcs', ' ctn'))}")
    if rng.random() < mess.herring_rate:
        parts.append(_pick(rng, HERRINGS))

    origin = NO_ORIGIN
    if rng.random() < 0.8:
        origin = _pick(rng, tuple(COUNTRIES))
        name = _pick(rng, COUNTRIES[origin])
        parts.append(
            _pick(
                rng,
                (f"made in {name}", f"origin {name}", f"{name} origin", f"coo {origin.lower()}"),
            )
        )
    words = " ".join(parts).split(" ")
    words = [_typo(rng, w) if rng.random() < mess.typo_rate else w for w in words]
    text = " ".join(words)
    # A line that does not fit would lose its end, and the origin with it. Draw another.
    return Line(text, goods.codes[facts], origin) if len(text) <= MAX_TEXT else make_line(rng, mess)


def make_lines(count: int, seed: int, mess: Mess = TIDY) -> list[Line]:
    rng = np.random.default_rng(seed)
    return [make_line(rng, mess) for _ in range(count)]


def training_lines(count: int, seed: int) -> list[Line]:
    """Lines of every degree of mess, with invented brands, so that none can be learnt by heart.

    The names in ``NEW_BRANDS`` are never among them on purpose; they are for testing only.
    """
    rng = np.random.default_rng(seed)
    lines = []
    for _ in range(count):
        letters = rng.choice(list(string.ascii_lowercase), int(rng.integers(4, 10)))
        mess = Mess(float(rng.uniform(0, 0.18)), float(rng.uniform(0, 0.7)), ("".join(letters),))
        lines.append(make_line(rng, mess))
    return lines

"""Made-up shoppers: what they want, and how they say it.

Every idea can be said in an *everyday* way, which the shop's staff thought of when they labelled
examples, or in a *loose* way, which only turns up in the search log.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .catalogue import BRANDS, COLOURS, PEOPLE, TYPES, Catalogue
from .filters import Filter, run

Phrases = tuple[tuple[str, ...], tuple[str, ...]]  # everyday, loose

TYPE_WORDS: dict[str, Phrases] = {
    "boots": (("walking boots", "hiking boots", "boots"), ("stompers", "hill boots")),
    "jacket": (("jacket", "coat"), ("anorak", "shell")),
    "tent": (("tent", "camping tent"), ("shelter", "bivvy")),
    "rucksack": (("rucksack", "backpack"), ("daypack", "pack")),
    "sleeping-bag": (("sleeping bag",), ("doss bag", "down bag")),
    "stove": (("stove", "camping stove"), ("burner", "cooker")),
    "trousers": (("trousers", "walking trousers"), ("bottoms", "strides")),
    "fleece": (("fleece", "fleece top"), ("midlayer", "woolly")),
    "poles": (("walking poles", "poles"), ("trekking sticks", "sticks")),
    "head-torch": (("head torch", "torch"), ("headlamp", "lamp")),
}
COLOUR_WORDS: dict[str, Phrases] = {
    "red": (("red",), ("scarlet",)),
    "blue": (("blue",), ("navy",)),
    "green": (("green",), ("olive",)),
    "black": (("black",), ("jet",)),
    "orange": (("orange",), ("rust",)),
    "grey": (("grey",), ("charcoal",)),
}
PERSON_WORDS: dict[str, Phrases] = {
    "women": (("women's", "for women"), ("ladies", "for my wife", "for her")),
    "men": (("men's", "for men"), ("gents", "for my husband", "for him")),
    "kids": (("kids", "for children"), ("junior", "for my son", "for my daughter")),
}
BRAND_WORDS: Phrases = (("{}", "by {}"), ("made by {}", "{} ones"))
NOT_BRAND_WORDS: Phrases = (("not {}",), ("anything but {}", "no {}", "avoid {}"))
MAX_WORDS: Phrases = (
    ("under {} pounds", "under {}"),
    ("{} quid max", "no more than {}", "budget {}", "less than {} quid"),
)
MIN_WORDS: Phrases = (("over {} pounds", "over {}"), ("at least {}", "{} or more"))
FLAG_WORDS: dict[str, Phrases] = {
    "waterproof": (("waterproof",), ("for the rain", "that keeps the wet out")),
    "light": (("lightweight", "light"), ("ultralight", "that weighs nothing")),
    "rated": (("top rated", "highly rated"), ("people love", "with good reviews")),
    "cheapest": (("cheapest", "the cheapest"), ("on a shoestring", "best price")),
}
OPENERS = ("", "", "", "i need", "looking for", "show me", "do you have")

# Parts that read naturally before the product. Everything else follows it.
_BEFORE = ("cheapest", "rated", "colour", "light", "waterproof", "person", "brand")


@dataclass(frozen=True)
class Search:
    """One search: the words, what was meant, and whether any of it was said in a loose way."""

    text: str
    meant: Filter
    loose: bool


def draw_filter(rng: np.random.Generator, shop: Catalogue) -> Filter:
    """A believable request: two to five parts that match something, but not half the shop."""
    while True:
        picks: dict[str, object] = {"type": str(rng.choice(TYPES))}
        extras = ["brand", "not_brand", "colour", "person", "max", "min"]
        extras += ["waterproof", "light", "rated", "cheapest"]
        weight = np.array([0.1, 0.1, 0.13, 0.14, 0.2, 0.05, 0.11, 0.07, 0.05, 0.05])
        for name in rng.choice(extras, size=rng.integers(1, 5), replace=False, p=weight):
            if name in ("brand", "not_brand"):
                picks[name] = str(rng.choice(BRANDS))
            elif name == "colour":
                picks[name] = str(rng.choice(COLOURS))
            elif name == "person":
                picks[name] = str(rng.choice(PEOPLE))
            elif name in ("max", "min"):
                picks[name] = int(rng.integers(4, 41) * 5)
            else:
                picks[name] = True
        if "brand" in picks and "not_brand" in picks:
            continue
        if picks.get("min", 0) >= picks.get("max", 10**6):  # type: ignore[operator]
            continue
        query = Filter(**picks)  # type: ignore[arg-type]
        if run(query, shop).any():
            return query


def say(query: Filter, rng: np.random.Generator, looseness: float) -> Search:
    """Puts a request into words."""
    loose = False

    def pick(phrases: Phrases) -> str:
        nonlocal loose
        use_loose = rng.random() < looseness
        loose |= use_loose
        return str(rng.choice(phrases[1] if use_loose else phrases[0]))

    parts: dict[str, str] = {}
    for name in query.clauses():
        value = getattr(query, name)
        if name == "type":
            continue
        if name == "colour":
            parts[name] = pick(COLOUR_WORDS[value])
        elif name == "person":
            parts[name] = pick(PERSON_WORDS[value])
        elif name in FLAG_WORDS:
            parts[name] = pick(FLAG_WORDS[name])
        else:
            words = {
                "brand": BRAND_WORDS,
                "not_brand": NOT_BRAND_WORDS,
                "max": MAX_WORDS,
                "min": MIN_WORDS,
            }[name]
            parts[name] = pick(words).format(value)
    before, after = [], []
    for name in _BEFORE:
        if name in parts:
            phrase = parts[name]
            follows = phrase.split()[0] in {"for", "by", "made", "that", "people", "with", "on"}
            (after if follows else before).append(phrase)
    after += [parts[n] for n in ("not_brand", "max", "min") if n in parts]
    rng.shuffle(after)
    words = [str(rng.choice(OPENERS)), *before, pick(TYPE_WORDS[query.type or ""]), *after]
    return Search(" ".join(w for w in words if w), query, loose)


def draw_searches(
    count: int, seed: int, shop: Catalogue, looseness: float, avoid: set[str] | None = None
) -> list[Search]:
    """Different searches, none of them in ``avoid``, so that test searches are never trained on."""
    rng = np.random.default_rng(seed)
    seen = set(avoid or ())
    found: list[Search] = []
    while len(found) < count:
        search = say(draw_filter(rng, shop), rng, looseness)
        if search.text not in seen:
            seen.add(search.text)
            found.append(search)
    return found

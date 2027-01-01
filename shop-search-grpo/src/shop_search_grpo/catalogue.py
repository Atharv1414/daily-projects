"""The shop: 1,500 made-up products held as columns, so that a filter is a few array comparisons."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

TYPES = (
    "boots",
    "jacket",
    "tent",
    "rucksack",
    "sleeping-bag",
    "stove",
    "trousers",
    "fleece",
    "poles",
    "head-torch",
)
BRANDS = ("kestrel", "norrland", "tarnside", "oxbow", "vardy", "quill", "summerhowe", "brack")
COLOURS = ("red", "blue", "green", "black", "orange", "grey")
PEOPLE = ("women", "men", "kids")

# Typical price in pounds and weight in grams for each type.
_PRICE = (120, 140, 210, 85, 130, 55, 65, 60, 45, 38)
_WEIGHT = (1250, 520, 2400, 1100, 1300, 340, 380, 340, 480, 95)
_WORN = {"boots", "jacket", "trousers", "fleece"}
_CAN_BE_WATERPROOF = {"boots", "jacket", "tent", "rucksack", "trousers", "head-torch"}


@dataclass(frozen=True)
class Catalogue:
    """One array per column. Product ids are positions."""

    type: np.ndarray
    brand: np.ndarray
    colour: np.ndarray
    person: np.ndarray  # -1 where it does not matter who it is for
    price: np.ndarray
    light: np.ndarray
    waterproof: np.ndarray
    rating: np.ndarray

    def __len__(self) -> int:
        return len(self.price)

    def describe(self, i: int) -> str:
        person = f" ({PEOPLE[self.person[i]]})" if self.person[i] >= 0 else ""
        traits = [
            n for n, on in (("waterproof", self.waterproof[i]), ("light", self.light[i])) if on
        ]
        return (
            f"{BRANDS[self.brand[i]].title()} {COLOURS[self.colour[i]]} "
            f"{TYPES[self.type[i]].replace('-', ' ')}{person}, £{self.price[i]}, "
            f"{self.rating[i]:.1f} stars{', ' + ', '.join(traits) if traits else ''}"
        )


@lru_cache(maxsize=4)
def build_catalogue(size: int = 1500, seed: int = 11) -> Catalogue:
    rng = np.random.default_rng(seed)
    kind = rng.integers(len(TYPES), size=size)
    brand = rng.choice(
        len(BRANDS), size=size, p=np.array([0.2, 0.16, 0.15, 0.13, 0.12, 0.1, 0.08, 0.06])
    )
    quality = rng.normal(0, 1, size)
    premium = np.linspace(0.35, -0.25, len(BRANDS))[brand]
    price = np.array(_PRICE)[kind] * np.exp(0.38 * quality + premium + rng.normal(0, 0.12, size))
    price = np.maximum(8, np.round(price / 5) * 5).astype(int)
    weight = np.array(_WEIGHT)[kind] * np.exp(rng.normal(0, 0.28, size) - 0.06 * quality)
    light = weight < np.array(_WEIGHT)[kind] * 0.85
    can = np.isin(np.array(TYPES)[kind], list(_CAN_BE_WATERPROOF))
    waterproof = can & (rng.random(size) < 0.35 + 0.12 * quality)
    worn = np.isin(np.array(TYPES)[kind], list(_WORN))
    person = np.where(worn, rng.choice(3, size=size, p=[0.42, 0.42, 0.16]), -1)
    rating = np.clip(np.round(3.9 + 0.35 * quality + rng.normal(0, 0.4, size), 1), 1, 5)
    return Catalogue(
        kind, brand, rng.integers(len(COLOURS), size=size), person, price, light, waterproof, rating
    )

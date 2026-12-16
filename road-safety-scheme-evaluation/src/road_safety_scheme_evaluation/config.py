"""Settings for the invented county, and the assumptions behind the money."""

from __future__ import annotations

from dataclasses import dataclass, field

YEARS = tuple(range(2016, 2026))

# The council picks sites on their last three years, so that is the "before" period.
BEFORE_YEARS = 3

# The police moved to injury-based recording from 1 January 2021.
RECORDING_CHANGE = 2021

KINDS = ("priority junction", "signal junction", "roundabout", "link")


@dataclass(frozen=True)
class Scheme:
    """A type of scheme. The true effect is used to make the data and to mark the methods, never
    by the analysis itself."""

    name: str
    true_effect: float
    capital: float
    yearly: float
    kinds: tuple[str, ...]


SCHEMES = (
    Scheme("Junction redesign", 0.66, 640_000, 2_000, ("priority junction", "roundabout")),
    Scheme("Signal upgrade", 0.80, 190_000, 5_000, ("signal junction",)),
    Scheme("Speed cameras", 0.78, 85_000, 11_000, ("link",)),
    Scheme("Pedestrian crossing", 0.90, 110_000, 3_000, ("link", "signal junction")),
    Scheme("Speed-activated sign", 1.00, 14_000, 900, ("priority junction", "link")),
)

# Collisions each year, relative to 2018, beyond what traffic alone explains.
YEAR_EFFECT = {
    2016: 1.06,
    2017: 1.04,
    2018: 1.00,
    2019: 0.99,
    2020: 0.80,
    2021: 0.88,
    2022: 0.92,
    2023: 0.91,
    2024: 0.89,
    2025: 0.88,
}


@dataclass(frozen=True)
class World:
    """Everything the generator needs. Smaller worlds are used in the tests."""

    seed: int = 20
    sites: int = 2_400
    treated_per_wave: int = 60
    waves: tuple[int, ...] = (2019, 2020)
    # Variance of the hidden differences between sites that no survey explains.
    dispersion: float = 0.45
    # Collisions on roads the council does not count as a site.
    noise_collisions: int = 7_000
    year_effect: dict[int, float] = field(default_factory=lambda: dict(YEAR_EFFECT))


@dataclass(frozen=True)
class Money:
    """Assumed values, rounded, in the region of those the Department for Transport publishes."""

    fatal: float = 2_400_000
    serious: float = 275_000
    slight: float = 28_000
    discount: float = 0.035
    life_years: int = 10


SNAP_METRES = 60.0
EAST = (400_000, 460_000)
NORTH = (250_000, 300_000)

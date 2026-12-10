"""Seed science used in decisions. Pure functions, no database.

The web client has the same sowing calculation (web/src/lib/sowing.js); both are tested against
contract/examples.json.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb, sqrt

Z95 = 1.959964


def wilson_interval(successes: int, trials: int, z: float = Z95) -> tuple[float, float]:
    """95% interval for a proportion. Sensible for 20 seeds on damp kitchen paper, where the
    textbook normal interval gives limits above 100%."""
    if trials <= 0:
        return 0.0, 1.0
    p = successes / trials
    z2 = z * z
    centre = (p + z2 / (2 * trials)) / (1 + z2 / trials)
    half = z * sqrt(p * (1 - p) / trials + z2 / (4 * trials * trials)) / (1 + z2 / trials)
    return max(0.0, centre - half), min(1.0, centre + half)


def germination_now(tested_rate: float, years_since_test: float, half_life_years: float) -> float:
    """Expected germination today. Seed ages slowly at first and then quickly, so the decline is
    2 ** -(t / half_life) ** 2 and not a plain exponential. At t = half_life half are alive."""
    if half_life_years <= 0:
        raise ValueError("half life must be positive")
    age = max(0.0, years_since_test) / half_life_years
    return tested_rate * 2 ** -(age * age)


def chance_of_at_least(wanted: int, sown: int, germination: float) -> float:
    """Binomial tail: probability that `wanted` or more of `sown` seeds come up."""
    if wanted <= 0:
        return 1.0
    if wanted > sown:
        return 0.0
    p = min(1.0, max(0.0, germination))
    miss = sum(comb(sown, k) * p**k * (1 - p) ** (sown - k) for k in range(wanted))
    return max(0.0, 1.0 - miss)


def seeds_to_sow(plants: int, germination: float, confidence: float = 0.9, limit: int = 200) -> int:
    """Fewest seeds that give at least `plants` seedlings with the given confidence.

    Returns `limit` when even that many would not do it."""
    if plants <= 0:
        return 0
    for sown in range(plants, limit + 1):
        if chance_of_at_least(plants, sown, germination) >= confidence:
            return sown
    return limit


@dataclass(frozen=True)
class CrossingVerdict:
    level: str  # "true", "check" or "crossed"
    reasons: tuple[str, ...]

    @property
    def to_shelf(self) -> bool:
        return self.level == "true"


def crossing_risk(
    *,
    pollination: str,
    isolation_m: int,
    min_plants: int,
    plants: int,
    nearest_m: int | None,
    protected: bool,
) -> CrossingVerdict:
    """Will the saved seed grow into the same variety?

    `nearest_m` is the distance to another variety of the same species that flowered at the same
    time (None: there was none). `protected` means the flowers were bagged, caged or
    hand-pollinated. Insects and wind carry pollen between varieties, so distance matters; too few
    parent plants shrink the gene pool even when nothing crossed."""
    reasons: list[str] = []
    level = "true"
    if nearest_m is not None and not protected and nearest_m < isolation_m:
        if pollination == "self" or nearest_m >= isolation_m / 2:
            level = "check"
            reasons.append(
                f"Another variety flowered {nearest_m} m away. We ask for {isolation_m} m."
            )
        else:
            level = "crossed"
            carrier = "Insects" if pollination == "insect" else "Wind"
            reasons.append(
                f"{carrier} will have carried pollen from {nearest_m} m away. "
                f"We ask for {isolation_m} m or bagged flowers."
            )
    if plants < min_plants:
        if level == "true":
            level = "check"
        noun = "plant" if plants == 1 else "plants"
        reasons.append(
            f"Seed came from {plants} {noun}. We ask for {min_plants} to keep the variety healthy."
        )
    return CrossingVerdict(level, tuple(reasons))

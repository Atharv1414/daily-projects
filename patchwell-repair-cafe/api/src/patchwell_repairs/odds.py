"""How likely is a fix? Beta-binomial shrinkage, because some parts have only been tried twice.

Two wins out of two is not a 100% chance. Each part starts from its item's overall rate, worth
`STRENGTH` earlier attempts, and its own record takes over as it grows.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

STRENGTH = 8.0
Z80 = 1.2816  # 80% interval


@dataclass(frozen=True)
class Odds:
    tried: int
    fixed: int
    chance: float
    low: float
    high: float

    def as_dict(self) -> dict:
        return {
            "tried": self.tried,
            "fixed": self.fixed,
            "chance": round(self.chance, 3),
            "low": round(self.low, 3),
            "high": round(self.high, 3),
            # Never 0 or 10: we have been surprised in both directions.
            "out_of_ten": max(1, min(9, round(self.chance * 10))),
        }


def shrink(fixed: int, tried: int, centre: float, strength: float = STRENGTH) -> float:
    """Posterior mean with a Beta prior centred on `centre`."""
    return (fixed + strength * centre) / (tried + strength)


def odds(fixed: int, tried: int, centre: float) -> Odds:
    """The estimate with an 80% Wilson interval on the evidence plus the prior."""
    if not 0 <= fixed <= tried:
        raise ValueError("fixed must be between 0 and tried")
    p = shrink(fixed, tried, centre)
    n = tried + STRENGTH
    spread = Z80 * sqrt(p * (1 - p) / n + Z80**2 / (4 * n**2))
    middle = p + Z80**2 / (2 * n)
    scale = 1 + Z80**2 / n
    return Odds(
        tried, fixed, p, max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)
    )

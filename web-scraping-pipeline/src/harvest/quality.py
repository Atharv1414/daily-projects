"""Checks on a whole run. Every record can be valid while the run as a whole is wrong."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from statistics import median

from .clean import Book, Cleaned
from .config import Config

CHECKS = ("reject_rate", "volume_drop", "price_shift")


@dataclass(frozen=True)
class Check:
    """A share that must not go over its limit, unless an operator accepted it for this run."""

    name: str
    value: float
    limit: float
    accepted: bool = False

    @property
    def passed(self) -> bool:
        return self.value <= self.limit

    @property
    def blocks(self) -> bool:
        return not self.passed and not self.accepted

    def __str__(self) -> str:
        return f"{self.name} is {self.value:,.0%}, over the {self.limit:.0%} limit"


def volume_drop(now: int, before: Sequence[int]) -> float | None:
    """How far this run falls short of a typical one. The median ignores a single odd run."""
    usual = median(before) if before else 0
    return max(0.0, 1 - now / usual) if usual else None


def price_shift(now: Mapping[str, int], before: Mapping[str, int]) -> float | None:
    """The typical relative price change, up or down, among books seen before.

    A few real price changes leave the median at zero. A new currency or a misplaced decimal
    point moves every price, and so moves the median.
    """
    moves = [abs(now[k] - before[k]) / before[k] for k in now.keys() & before.keys()]
    return median(moves) if moves else None


def assess(
    cleaned: Cleaned,
    config: Config,
    complete: bool,
    volumes: Sequence[int] = (),
    prices: Mapping[str, int] | None = None,
    accept: Collection[str] = (),
) -> list[Check]:
    """Checks with no history to compare against are left out rather than passed."""
    found = {"reject_rate": (cleaned.reject_rate, config.max_reject_rate)}
    if complete:  # an incomplete run is expected to be short, and is already marked partial
        found["volume_drop"] = (volume_drop(len(cleaned.records), volumes), config.max_volume_drop)
    current = {r.external_id: r.price_pence for r in cleaned.records if isinstance(r, Book)}
    found["price_shift"] = (price_shift(current, prices or {}), config.max_price_shift)
    return [
        Check(name, value, limit, name in accept)
        for name, (value, limit) in found.items()
        if value is not None
    ]

"""Partition definitions and the mappings that say which upstream partitions a partition reads.

Partition sets grow with the clock: a daily asset has one partition per *complete* day before
``as_of``, so the same definition yields more keys tomorrow than today.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

UNPARTITIONED_KEY = "all"


class PartitionsDef(Protocol):
    def keys(self, as_of: date) -> list[str]: ...


@dataclass(frozen=True)
class Unpartitioned:
    def keys(self, as_of: date) -> list[str]:
        return [UNPARTITIONED_KEY]


@dataclass(frozen=True)
class DailyPartitions:
    start: date

    def keys(self, as_of: date) -> list[str]:
        days = (as_of - self.start).days
        return [(self.start + timedelta(days=i)).isoformat() for i in range(max(days, 0))]


@dataclass(frozen=True)
class MonthlyPartitions:
    """One partition per month that has at least one complete day before ``as_of``."""

    start: date

    def keys(self, as_of: date) -> list[str]:
        last_day = as_of - timedelta(days=1)
        if last_day < self.start:
            return []
        keys = []
        year, month = self.start.year, self.start.month
        while (year, month) <= (last_day.year, last_day.month):
            keys.append(f"{year:04d}-{month:02d}")
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return keys


class PartitionMapping(Protocol):
    def upstream_keys(self, downstream_key: str, upstream_keys: list[str]) -> list[str]: ...


@dataclass(frozen=True)
class Identity:
    def upstream_keys(self, downstream_key: str, upstream_keys: list[str]) -> list[str]:
        return [downstream_key] if downstream_key in set(upstream_keys) else []


@dataclass(frozen=True)
class AllPartitions:
    """The downstream partition reads every upstream partition (e.g. an SCD2 dimension)."""

    def upstream_keys(self, downstream_key: str, upstream_keys: list[str]) -> list[str]:
        return list(upstream_keys)


@dataclass(frozen=True)
class DaysOfMonth:
    """A monthly partition reads every daily partition in that month."""

    def upstream_keys(self, downstream_key: str, upstream_keys: list[str]) -> list[str]:
        return [k for k in upstream_keys if k[:7] == downstream_key]


@dataclass(frozen=True)
class MonthOfDay:
    """A daily partition reads the monthly partition it falls in."""

    def upstream_keys(self, downstream_key: str, upstream_keys: list[str]) -> list[str]:
        month = downstream_key[:7]
        return [month] if month in set(upstream_keys) else []


@dataclass(frozen=True)
class DayWindow:
    """A daily partition reads daily partitions from ``back`` days before to ``forward`` after.

    ``DayWindow(back=6)`` is a trailing week; ``DayWindow(forward=30)`` is "everything that can
    still arrive late for this day", e.g. returns received up to 30 days after the order.
    """

    back: int = 0
    forward: int = 0

    def upstream_keys(self, downstream_key: str, upstream_keys: list[str]) -> list[str]:
        day = date.fromisoformat(downstream_key)
        wanted = {
            (day + timedelta(days=offset)).isoformat()
            for offset in range(-self.back, self.forward + 1)
        }
        return [k for k in upstream_keys if k in wanted]


def parse_range(spec: str, keys: list[str]) -> list[str]:
    """Select keys by ``a..b`` (inclusive), a comma list, or ``*``."""
    if spec in ("*", ""):
        return list(keys)
    if ".." in spec:
        low, high = spec.split("..", 1)
        return [k for k in keys if (not low or k >= low) and (not high or k <= high)]
    wanted = {s.strip() for s in spec.split(",")}
    return [k for k in keys if k in wanted]

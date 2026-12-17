"""Settings from the environment. Every value has a default so the demo runs from a clone."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time

# The seeded history is written as of this morning, so the demo and the recorded contract
# never drift with the calendar.
DEMO_TODAY = date(2027, 3, 12)
DEMO_NOW = datetime.combine(DEMO_TODAY, time(10, 0), tzinfo=UTC)

# Demo credentials for invented readers. They only open an in-memory database of
# invented data and are printed in the README on purpose.
DEMO_READER_TOKEN = "SALT-READ-TERN-4471"
DEMO_SECOND_READER_TOKEN = "SALT-READ-SKUA-2093"
DEMO_EDITOR_TOKEN = "SALT-EDIT-0001"


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    mongo_url: str | None = field(default_factory=lambda: os.environ.get("MONGO_URL"))
    database: str = field(default_factory=lambda: os.environ.get("SALTMARSH_DB", "saltmarsh"))
    lease_minutes: int = field(default_factory=lambda: _int("LEASE_MINUTES", 45))
    shortlist_threshold: float = 14.0  # out of 20, after calibration
    disagreement_points: int = 5  # two reads this far apart need a third
    seed: bool = True
    log_level: str = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))
    fixed_now: datetime | None = DEMO_NOW

    @property
    def in_memory(self) -> bool:
        return not self.mongo_url


class Clock:
    """Injectable time: fixed in the demo and tests, the real clock otherwise."""

    def __init__(self, fixed: datetime | None = None) -> None:
        self._fixed = fixed

    def now(self) -> datetime:
        return self._fixed if self._fixed is not None else datetime.now(UTC)

    def today(self) -> date:
        return self.now().date()

    def set(self, moment: datetime) -> None:
        self._fixed = moment


# An invented author's submission, so the status page can be tried from the README.
DEMO_STATUS_TOKEN = "K7QP-M2XW"

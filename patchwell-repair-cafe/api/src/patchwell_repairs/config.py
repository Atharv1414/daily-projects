"""Settings from the environment. Every value has a default so the demo runs from a clone."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")

# The demo is frozen on the morning of a session, so the bench page has a queue to work through
# and the recorded contract never drifts with the calendar.
DEMO_NOW = datetime(2027, 1, 9, 8, 30, tzinfo=LONDON)

# Opens only an in-memory database of invented data. Printed in the README on purpose.
DEMO_BENCH_TOKEN = "PATCH-BENCH-2027"
DEMO_TICKET_REF = "PC-4417"
DEMO_TICKET_TOKEN = "WREN-7K2M"


@dataclass(frozen=True)
class Settings:
    mongo_url: str | None = field(default_factory=lambda: os.environ.get("MONGO_URL"))
    database: str = field(default_factory=lambda: os.environ.get("PATCHWELL_DB", "patchwell"))
    # Only used when MONGO_URL is set. Without it nobody can open the bench page.
    bench_token: str | None = field(default_factory=lambda: os.environ.get("BENCH_TOKEN"))
    log_level: str = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))
    seed: bool = True

    @property
    def in_memory(self) -> bool:
        return not self.mongo_url


class Clock:
    """Injectable time: fixed in the demo and tests, the real London clock otherwise."""

    def __init__(self, fixed: datetime | None = None) -> None:
        self._fixed = fixed

    def now(self) -> datetime:
        return self._fixed if self._fixed is not None else datetime.now(LONDON)

    def today(self) -> date:
        return self.now().astimezone(LONDON).date()

    def set(self, moment: datetime) -> None:
        self._fixed = moment

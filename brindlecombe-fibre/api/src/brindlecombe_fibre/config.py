"""Settings from the environment, with a clock that tests and the contract can freeze."""

from __future__ import annotations

import os
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

DEV_SECRET = "dev-only-secret-change-me-dev-only-secret"
DEV_STAFF_PIN = "482916"  # documented demo PIN; override with STAFF_PIN outside development


def _today() -> date:
    return date.today()


@dataclass
class Settings:
    database_url: str = "sqlite:///./brindlecombe.db"
    secret: str = DEV_SECRET
    staff_pin: str = DEV_STAFF_PIN
    token_ttl: timedelta = timedelta(hours=8)
    crews_per_month: int = 2  # how many cabinet areas the civils crews can build a month
    pledges_per_minute: int = 5  # per client address, to slow down scripted fake pledges
    log_level: str = "INFO"
    clock: Callable[[], date] = field(default=_today)
    code_rng: random.Random | None = None  # seeded only for the recorded contract

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=os.environ.get("DATABASE_URL", cls.database_url),
            secret=os.environ.get("APP_SECRET", DEV_SECRET),
            staff_pin=os.environ.get("STAFF_PIN", DEV_STAFF_PIN),
            crews_per_month=int(os.environ.get("CREWS_PER_MONTH", "2")),
            pledges_per_minute=int(os.environ.get("PLEDGES_PER_MINUTE", "5")),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )

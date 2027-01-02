"""Settings from the environment, with a clock and random source that tests can fix."""

from __future__ import annotations

import os
import random
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

DEV_SECRET = "dev-only-secret-change-me"


def _now() -> datetime:
    """Local time at the pier, without a zone, as timetables are written."""
    return datetime.now(ZoneInfo("Europe/London")).replace(tzinfo=None, microsecond=0)


@dataclass
class Settings:
    database_url: str = "sqlite:///./hestray.db"
    secret: str = DEV_SECRET
    log_level: str = "INFO"
    clock: Callable[[], datetime] = field(default=_now)
    random: random.Random = field(default_factory=secrets.SystemRandom)

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=os.environ.get("DATABASE_URL", cls.database_url),
            secret=os.environ.get("APP_SECRET", DEV_SECRET),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )

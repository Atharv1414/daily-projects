"""Settings from the environment, with a clock that tests and the contract can freeze."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

DEV_SECRET = "dev-only-secret-change-me-dev-only-secret"


def _system_clock() -> datetime:
    # Naive local (Europe/London) time: Kelderby only operates in one time zone, and the
    # slots are defined in local wall-clock hours. See docs/ARCHITECTURE.md.
    return datetime.now().replace(microsecond=0)


@dataclass
class Settings:
    database_url: str = "sqlite:///./steepside.db"
    secret: str = DEV_SECRET
    token_ttl: timedelta = timedelta(hours=12)
    booking_horizon_days: int = 14
    lead_minutes: int = 30  # a scheduled slot must start at least this far ahead
    express_window_minutes: int = 90
    two_wheel_capacity: int = 6  # jobs per two-hour slot
    trike_capacity: int = 2
    max_login_failures: int = 5
    login_lockout: timedelta = timedelta(minutes=10)
    log_level: str = "INFO"
    clock: Callable[[], datetime] = field(default=_system_clock)

    @classmethod
    def from_env(cls) -> Settings:
        settings = cls(
            database_url=os.environ.get("DATABASE_URL", cls.database_url),
            secret=os.environ.get("STEEPSIDE_SECRET", DEV_SECRET),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )
        if len(settings.secret) < 32:
            raise ValueError("STEEPSIDE_SECRET must be at least 32 characters")
        return settings

    def now(self) -> datetime:
        return self.clock()

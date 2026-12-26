"""Settings from the environment, with defaults that suit a laptop."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///wrenfield.db"
    # Signs the codes that let someone manage a visit. Set your own outside a demo.
    code_secret: str = "demo-only-not-a-real-secret"
    hold_minutes: int = 10
    notice_minutes: int = 120  # the soonest a visit can start
    horizon_days: int = 90
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ
        return cls(
            database_url=env.get("DATABASE_URL", cls.database_url),
            code_secret=env.get("WRENFIELD_CODE_SECRET", cls.code_secret),
            hold_minutes=int(env.get("WRENFIELD_HOLD_MINUTES", cls.hold_minutes)),
            notice_minutes=int(env.get("WRENFIELD_NOTICE_MINUTES", cls.notice_minutes)),
            horizon_days=int(env.get("WRENFIELD_HORIZON_DAYS", cls.horizon_days)),
            log_level=env.get("WRENFIELD_LOG_LEVEL", cls.log_level),
        )

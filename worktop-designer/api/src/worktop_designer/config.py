"""Settings from the environment (12-factor), with safe local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Settings:
    database_url: str
    today: date | None  # pinned "today" for demos and recorded contracts
    lead_weeks: int  # earliest booking is this many whole weeks after today
    weekly_capacity_tenths: int
    log_level: str

    @classmethod
    def from_env(cls) -> Settings:
        today = os.environ.get("ASHGROVE_TODAY")
        return cls(
            database_url=os.environ.get("DATABASE_URL", "sqlite:///ashgrove.db"),
            today=date.fromisoformat(today) if today else None,
            lead_weeks=int(os.environ.get("ASHGROVE_LEAD_WEEKS", "2")),
            weekly_capacity_tenths=int(os.environ.get("ASHGROVE_WEEKLY_TENTHS", "1100")),
            log_level=os.environ.get("ASHGROVE_LOG_LEVEL", "INFO"),
        )

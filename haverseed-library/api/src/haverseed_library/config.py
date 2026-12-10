"""Settings from environment variables. Everything has a default that works offline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date

# Demo cards, printed in the README. Only their SHA-256 hashes are stored in the database.
DEMO_MEMBER_CARD = "HAV-FERN-2041"
DEMO_NEW_CARD = "HAV-MOSS-2077"
DEMO_LIBRARIAN_CARD = "HAV-DESK-0001"
DEMO_TODAY = date(2027, 3, 13)


@dataclass(frozen=True)
class Settings:
    mongo_url: str | None = None
    database: str = "haverseed"
    today: date | None = DEMO_TODAY
    seed: int = 7
    seed_on_start: bool = True
    packets_per_season: int = 6
    log_level: str = "INFO"

    @property
    def in_memory(self) -> bool:
        return not self.mongo_url

    def current_date(self) -> date:
        return self.today or date.today()

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ.get
        raw_today = env("HAVERSEED_TODAY", DEMO_TODAY.isoformat())
        return cls(
            mongo_url=env("MONGO_URL") or None,
            database=env("HAVERSEED_DATABASE", "haverseed"),
            today=None if raw_today == "real" else date.fromisoformat(raw_today),
            seed=int(env("HAVERSEED_SEED", "7")),
            seed_on_start=env("HAVERSEED_SEED_ON_START", "1") == "1",
            packets_per_season=int(env("HAVERSEED_PACKETS_PER_SEASON", "6")),
            log_level=env("HAVERSEED_LOG_LEVEL", "INFO"),
        )

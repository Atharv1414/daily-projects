"""Settings read from environment variables, with safe local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date

DEMO_VOLUNTEER_TOKEN = "wendlecombe-demo-volunteer"
DEMO_COORDINATOR_TOKEN = "wendlecombe-demo-coordinator"
"""Tokens used when none are configured. They are only accepted by the in-memory demo
database; a deployment with MONGO_URL must set WFB_VOLUNTEER_TOKENS and
WFB_COORDINATOR_TOKENS itself."""

DEMO_TODAY = date(2026, 12, 3)
"""The seeded data, the recorded contract and the tests all run 'as of' this date."""


def _split(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


@dataclass(frozen=True)
class Settings:
    mongo_url: str | None = None
    database: str = "wendlecombe_food_bank"
    volunteer_tokens: tuple[str, ...] = field(default_factory=tuple)
    coordinator_tokens: tuple[str, ...] = field(default_factory=tuple)
    seed_on_start: bool = True
    seed: int = 2026
    today: date | None = DEMO_TODAY
    log_level: str = "INFO"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    max_donation_lines: int = 60
    redemptions_before_review: int = 3
    review_window_days: int = 182

    @property
    def in_memory(self) -> bool:
        return not self.mongo_url

    def roles(self) -> dict[str, str]:
        """Maps each accepted token to its role. Demo tokens only work in memory."""
        volunteers = self.volunteer_tokens or ((DEMO_VOLUNTEER_TOKEN,) if self.in_memory else ())
        coordinators = self.coordinator_tokens or (
            (DEMO_COORDINATOR_TOKEN,) if self.in_memory else ()
        )
        roles = {t: "volunteer" for t in volunteers}
        roles.update({t: "coordinator" for t in coordinators})
        return roles

    def current_date(self) -> date:
        return self.today or date.today()

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        env = dict(os.environ if env is None else env)
        today_text = env.get("WFB_TODAY", DEMO_TODAY.isoformat())
        return cls(
            mongo_url=env.get("MONGO_URL") or None,
            database=env.get("WFB_DATABASE", "wendlecombe_food_bank"),
            volunteer_tokens=_split(env.get("WFB_VOLUNTEER_TOKENS", "")),
            coordinator_tokens=_split(env.get("WFB_COORDINATOR_TOKENS", "")),
            seed_on_start=env.get("WFB_SEED_ON_START", "1") not in {"0", "false", "no"},
            seed=int(env.get("WFB_SEED", "2026")),
            today=None if today_text == "live" else date.fromisoformat(today_text),
            log_level=env.get("WFB_LOG_LEVEL", "INFO").upper(),
            cors_origins=_split(env.get("WFB_CORS_ORIGINS", ""))
            or ("http://localhost:5173", "http://127.0.0.1:5173"),
        )

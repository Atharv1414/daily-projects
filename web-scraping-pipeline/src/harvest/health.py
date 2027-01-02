"""Is the data fresh? A cron job that silently stopped has no failed run to notice."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from .db import Database


@dataclass(frozen=True)
class Health:
    source: str
    state: str
    last_load: str | None = None
    age_hours: float | None = None
    message: str | None = None

    @property
    def healthy(self) -> bool:
        return self.state in ("ok", "partial")


def health(
    source: str,
    last_load: datetime | None,
    last_run: tuple[str, str | None] | None,
    now: datetime,
    max_age: timedelta,
) -> Health:
    """`last_run` is the status and message of the latest finished run, loaded or not."""
    status, message = last_run or (None, None)
    if last_load is None:
        return Health(source, "never loaded", message=message)
    age = now - last_load
    if status == "failed":
        state = "failing"
    elif age > max_age:
        state = "stale"
    else:
        state = "partial" if status == "partial" else "ok"
    when = last_load.isoformat(timespec="seconds")
    return Health(source, state, when, round(age.total_seconds() / 3600, 1), message)


def check_sources(
    db: Database, sources: Iterable[str], now: datetime, max_age: timedelta
) -> list[Health]:
    return [health(n, db.last_load(n), db.last_run(n), now, max_age) for n in sources]

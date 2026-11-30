"""A small, deterministic stand-in for the rail operator's timetable data.

The rate limiter is the point of this project, so the API it protects only needs to
return believable data. Everything here is generated from a seed: the same request
always gets the same answer, and nothing is fetched from the network.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta

STATIONS: dict[str, str] = {
    "LDS": "Leeds",
    "YRK": "York",
    "MAN": "Manchester Piccadilly",
    "SHF": "Sheffield",
    "NCL": "Newcastle",
    "HGT": "Harrogate",
    "HUL": "Hull",
    "BDI": "Bradford Interchange",
}

_OPERATORS = ("Northline", "Pennine Express", "Coastal Connect")


def stations() -> list[dict[str, str]]:
    return [{"crs": crs, "name": name} for crs, name in sorted(STATIONS.items())]


def departures(crs: str, at: datetime, limit: int = 8) -> list[dict[str, object]]:
    """Next ``limit`` departures from ``crs`` after ``at`` (deterministic per station and hour)."""
    rng = random.Random(f"{crs}:{at:%Y-%m-%d %H}")
    destinations = [c for c in STATIONS if c != crs]
    board: list[dict[str, object]] = []
    t = at.replace(second=0, microsecond=0)
    for _ in range(limit):
        t += timedelta(minutes=rng.randint(4, 15))
        delay = rng.choice([0, 0, 0, 0, 0, 2, 5, 11])
        board.append(
            {
                "scheduled": t.strftime("%H:%M"),
                "expected": "On time" if delay == 0 else (t + timedelta(minutes=delay)).strftime("%H:%M"),
                "destination": STATIONS[rng.choice(destinations)],
                "platform": str(rng.randint(1, 12)),
                "operator": rng.choice(_OPERATORS),
            }
        )
    return board


def journeys(origin: str, destination: str, at: datetime) -> list[dict[str, object]]:
    """Three journey options between two stations, with changes and fares."""
    rng = random.Random(f"{origin}>{destination}:{at:%Y-%m-%d %H}")
    options: list[dict[str, object]] = []
    depart = at.replace(second=0, microsecond=0)
    for _ in range(3):
        depart += timedelta(minutes=rng.randint(10, 35))
        duration = rng.randint(25, 140)
        changes = rng.choice([0, 0, 1, 1, 2])
        options.append(
            {
                "depart": depart.strftime("%H:%M"),
                "arrive": (depart + timedelta(minutes=duration)).strftime("%H:%M"),
                "duration_minutes": duration,
                "changes": changes,
                "fare_gbp": round(8.5 + duration * 0.21 + changes * 1.5, 2),
            }
        )
    return options

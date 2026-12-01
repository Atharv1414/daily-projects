"""Seeded synthetic data for a city cycle-hire scheme.

Trips follow a weekday commuter profile (peaks around 08:00 and 17:30) with a
flatter weekend curve, log-normal durations and a simple fare model. Docking
stations report a trip when the bike is docked, so trips are delivered in
hourly batches by *end* time: a trip that starts at 23:50 and ends at 00:10
arrives in the next day's first batch but still belongs to the earlier
``started_date`` partition.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta

import pyarrow as pa
import pyarrow.compute as pc

AREAS = [
    "Market Street", "Riverside", "Canal Basin", "Station Approach", "Cathedral Close", "Old Town",
    "University Park", "Harbour Quay", "Mill Lane", "Victoria Square", "Hospital Gate", "Science Park",
]  # fmt: skip
SUFFIXES = ["North", "South", "East", "West", "Central"]
STATIONS = [f"{area} {suffix}" for area in AREAS for suffix in SUFFIXES]  # 60 docking stations
FAULTY_STATIONS = [s for s in STATIONS if s.startswith("Riverside")]
"""Stations whose dock clocks ran an hour fast on the fault day (see :func:`apply_dock_clock_fault`)."""

_WEEKDAY_PROFILE = [1, 0.5, 0.3, 0.2, 0.3, 1, 4, 9, 12, 6, 4, 4, 5, 5, 4, 5, 7, 11, 10, 6, 4, 3, 2, 1.5]
_WEEKEND_PROFILE = [2, 1.5, 1, 0.5, 0.3, 0.4, 1, 2, 3, 5, 7, 8, 9, 9, 9, 8, 7, 6, 5, 4, 3, 2.5, 2, 2]

MEMBER_RATE_GBP = 1.65
CASUAL_RATE_GBP = 1.65
EBIKE_SURCHARGE_GBP = 1.00


def fare(duration_s: int, is_member: bool, is_ebike: bool) -> float:
    """Members ride the first 30 minutes free; everyone pays per started 30 minutes after that."""
    blocks = max(1, math.ceil(duration_s / 1800))
    charged = blocks - 1 if is_member else blocks
    rate = MEMBER_RATE_GBP if is_member else CASUAL_RATE_GBP
    return round(charged * rate + (EBIKE_SURCHARGE_GBP if is_ebike else 0.0), 2)


def generate_trips(start: date, days: int, seed: int = 42, weekday_trips: int = 1300) -> pa.Table:
    """Generate ``days`` days of trips. Includes a ``bike_type`` column (classic / ebike)."""
    rng = random.Random(seed)
    rows: dict[str, list] = {
        k: []
        for k in (
            "trip_id",
            "bike_id",
            "member_id",
            "start_station",
            "end_station",
            "started_at",
            "ended_at",
            "duration_s",
            "fare_gbp",
            "bike_type",
        )
    }
    for d in range(days):
        day = start + timedelta(days=d)
        weekend = day.weekday() >= 5
        profile = _WEEKEND_PROFILE if weekend else _WEEKDAY_PROFILE
        n = int((weekday_trips * (0.75 if weekend else 1.0)) * rng.uniform(0.92, 1.08))
        hours = rng.choices(range(24), weights=profile, k=n)
        starts = sorted(
            datetime(day.year, day.month, day.day, h) + timedelta(seconds=rng.randrange(3600)) for h in hours
        )
        for i, started in enumerate(starts, start=1):
            is_member = rng.random() < (0.55 if weekend else 0.72)
            is_ebike = rng.random() < 0.3
            duration = int(min(4 * 3600, max(60, rng.lognormvariate(math.log(780), 0.6))))
            if is_ebike:
                duration = int(duration * 0.8)
            start_station = rng.choice(STATIONS)
            rows["trip_id"].append(f"T{day:%y%m%d}-{i:05d}")
            rows["bike_id"].append(f"{'E' if is_ebike else 'B'}{rng.randrange(1, 900):04d}")
            rows["member_id"].append(f"M{rng.randrange(1, 1500):05d}" if is_member else None)
            rows["start_station"].append(start_station)
            rows["end_station"].append(rng.choice(STATIONS) if rng.random() < 0.85 else start_station)
            rows["started_at"].append(started)
            rows["ended_at"].append(started + timedelta(seconds=duration))
            rows["duration_s"].append(duration)
            rows["fare_gbp"].append(fare(duration, is_member, is_ebike))
            rows["bike_type"].append("ebike" if is_ebike else "classic")
    types = {
        "started_at": pa.timestamp("us"),
        "ended_at": pa.timestamp("us"),
        "duration_s": pa.int64(),
        "fare_gbp": pa.float64(),
    }
    return pa.table({k: pa.array(v, types.get(k, pa.string())) for k, v in rows.items()})


def apply_dock_clock_fault(trips: pa.Table, day: date, stations: list[str] = FAULTY_STATIONS) -> pa.Table:
    """Return trips as first delivered on ``day``: docks at ``stations`` stamped end times an hour late.

    That inflates ``duration_s`` by 3,600 seconds and over-charges fares, which
    is what the corrected full-day re-delivery later fixes.
    """
    started_day = pc.cast(pc.cast(trips["started_at"], pa.date32()), pa.string())
    hit = pc.and_(pc.equal(started_day, day.isoformat()), pc.is_in(trips["end_station"], pa.array(stations)))
    hit_list = hit.to_pylist()
    ended = trips["ended_at"].to_pylist()
    durations = trips["duration_s"].to_pylist()
    fares = trips["fare_gbp"].to_pylist()
    members = trips["member_id"].to_pylist()
    ebikes = trips["bike_type"].to_pylist()
    for i, h in enumerate(hit_list):
        if h:
            ended[i] = ended[i] + timedelta(hours=1)
            durations[i] += 3600
            fares[i] = fare(durations[i], members[i] is not None, ebikes[i] == "ebike")
    out = trips.set_column(
        trips.schema.get_field_index("ended_at"), "ended_at", pa.array(ended, pa.timestamp("us"))
    )
    out = out.set_column(
        out.schema.get_field_index("duration_s"), "duration_s", pa.array(durations, pa.int64())
    )
    return out.set_column(out.schema.get_field_index("fare_gbp"), "fare_gbp", pa.array(fares, pa.float64()))


def hourly_batches(trips: pa.Table) -> list[tuple[datetime, pa.Table]]:
    """Split trips into delivery batches by the hour they ended (docking time), in order."""
    hour = pc.floor_temporal(trips["ended_at"], unit="hour")
    batches = []
    for h in sorted(set(hour.to_pylist())):
        batches.append((h, trips.filter(pc.equal(hour, pa.scalar(h, pa.timestamp("us"))))))
    return batches


def for_day(trips: pa.Table, day: date) -> pa.Table:
    """All trips that started on ``day`` (a full-day extract)."""
    started_day = pc.cast(pc.cast(trips["started_at"], pa.date32()), pa.string())
    return trips.filter(pc.equal(started_day, day.isoformat()))

from datetime import date, timedelta

import pyarrow.compute as pc
import pytest

from cycle_hire_table.datagen import (
    FAULTY_STATIONS,
    apply_dock_clock_fault,
    fare,
    for_day,
    generate_trips,
    hourly_batches,
)


def test_generation_is_reproducible_and_seed_sensitive():
    a = generate_trips(date(2026, 11, 2), 2, seed=1, weekday_trips=100)
    assert a.equals(generate_trips(date(2026, 11, 2), 2, seed=1, weekday_trips=100))
    assert not a.equals(generate_trips(date(2026, 11, 2), 2, seed=2, weekday_trips=100))


def test_trips_are_internally_consistent():
    t = generate_trips(date(2026, 11, 7), 2, seed=3, weekday_trips=300)  # a weekend
    assert len(set(t["trip_id"].to_pylist())) == t.num_rows
    durations = pc.subtract(t["ended_at"], t["started_at"]).cast("int64").to_pylist()
    assert [d // 1_000_000 for d in durations] == t["duration_s"].to_pylist()
    assert pc.min(t["duration_s"]).as_py() >= 48  # e-bike trips are 80% of the 60 s floor
    assert set(t["bike_type"].to_pylist()) == {"classic", "ebike"}


@pytest.mark.parametrize(
    ("duration", "member", "ebike", "expected"),
    [
        (600, True, False, 0.0),
        (1801, True, False, 1.65),
        (600, False, False, 1.65),
        (3601, False, True, 5.95),
    ],
)
def test_fare_rules(duration, member, ebike, expected):
    assert fare(duration, member, ebike) == expected


def test_batches_follow_docking_time_and_cover_every_trip():
    t = generate_trips(date(2026, 11, 2), 1, seed=4, weekday_trips=200)
    batches = hourly_batches(t)
    assert sum(b.num_rows for _h, b in batches) == t.num_rows
    hours = [h for h, _b in batches]
    assert hours == sorted(hours)
    for h, b in batches:
        assert pc.min(b["ended_at"]).as_py() >= h
        assert pc.max(b["ended_at"]).as_py() < h + timedelta(hours=1)


def test_clock_fault_only_hits_the_faulty_day_and_stations():
    t = generate_trips(date(2026, 11, 2), 2, seed=5, weekday_trips=300)
    faulty = apply_dock_clock_fault(t, date(2026, 11, 3))
    changed = pc.not_equal(t["duration_s"], faulty["duration_s"])
    hits = t.filter(changed)
    assert hits.num_rows > 0
    assert set(hits["end_station"].to_pylist()) <= set(FAULTY_STATIONS)
    assert for_day(hits, date(2026, 11, 3)).num_rows == hits.num_rows
    assert pc.sum(faulty["fare_gbp"]).as_py() > pc.sum(t["fare_gbp"]).as_py()

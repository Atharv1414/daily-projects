"""Weekly impact figures for the public site, computed with aggregation pipelines over the
`week` field that every parcel, donation and write-off carries."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from pymongo.database import Database

from .inventory import iso
from .models import SourceShare, Stats, WeekStat

SOURCES = ("supermarket", "church", "school", "public", "business")


def _by_week(db: Database, collection: str, since: str, value: str) -> dict[str, float]:
    match: dict = {"week": {"$gte": since}}
    if collection == "parcels":
        match["status"] = {"$ne": "cancelled"}
    out: dict[str, float] = defaultdict(float)
    for row in db[collection].aggregate(
        [{"$match": match}, {"$group": {"_id": "$week", "v": {"$sum": value}}}]
    ):
        out[row["_id"]] = float(row["v"])
    return out


def weekly_stats(db: Database, today: date, weeks: int = 12) -> Stats:
    this_monday = today - timedelta(days=today.weekday())
    starts = [this_monday - timedelta(weeks=w) for w in range(weeks - 1, -1, -1)]
    since = iso(starts[0])
    parcels = _by_week(db, "parcels", since, 1)  # type: ignore[arg-type]
    people = _by_week(db, "parcels", since, "$people")
    donated = _by_week(db, "donations", since, "$grams")
    wasted = _by_week(db, "writeoffs", since, "$grams")

    rows = [
        WeekStat(
            week_start=s,
            parcels=int(parcels[iso(s)]),
            people=int(people[iso(s)]),
            donated_kg=round(donated[iso(s)] / 1000, 1),
            written_off_kg=round(wasted[iso(s)] / 1000, 1),
        )
        for s in starts
    ]
    by_source: dict[str, float] = defaultdict(float)
    for row in db.donations.aggregate(
        [
            {"$match": {"week": {"$gte": since}}},
            {"$group": {"_id": "$source", "grams": {"$sum": "$grams"}}},
        ]
    ):
        by_source[row["_id"]] = float(row["grams"])
    total_grams = sum(by_source.values()) or 1.0
    sources = sorted(
        (
            SourceShare(
                source=s,  # type: ignore[arg-type]
                kilograms=round(by_source[s] / 1000, 1),
                share=round(by_source[s] / total_grams, 3),
            )
            for s in SOURCES
        ),
        key=lambda x: -x.kilograms,
    )
    donated_kg = sum(r.donated_kg for r in rows)
    wasted_kg = sum(r.written_off_kg for r in rows)
    totals = {
        "parcels": float(sum(r.parcels for r in rows)),
        "people": float(sum(r.people for r in rows)),
        "donated_kg": round(donated_kg, 1),
        "written_off_kg": round(wasted_kg, 1),
        "waste_rate": round(wasted_kg / donated_kg, 4) if donated_kg else 0.0,
    }
    return Stats(as_of=today, weeks=rows, sources=sources, totals=totals)

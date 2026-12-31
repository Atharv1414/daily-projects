"""Data access. Every change to a firing is one conditional update.

The rule that matters: a kiln must never be overbooked, even when two members press
"reserve" in the same second. That is done with a single `update_one` whose filter
carries the business condition — status still open, enough litres left, this member
not already in the load — so the database decides, not the application. A matched
count of zero means somebody else got there first, and the service works out which
of the conditions failed only to write a decent error message.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from .db import FIRINGS, GLAZES, RECEIPTS
from .errors import CapacityError, ConflictError, NotFoundError

REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_reference(random: Any = secrets) -> str:
    """A short booking reference a member can read down the phone."""
    return "SF-" + "".join(random.choice(REFERENCE_ALPHABET) for _ in range(6))


def list_firings(
    database: Any,
    *,
    kiln_id: str | None = None,
    cone: str | None = None,
    status: str | None = "open",
    limit: int = 50,
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {}
    if kiln_id:
        query["kiln_id"] = kiln_id
    if cone:
        query["cone"] = cone
    if status:
        query["status"] = status
    cursor = database[FIRINGS].find(query).sort("starts_at", 1).limit(limit)
    return list(cursor)


def get_firing(database: Any, firing_id: str) -> dict[str, Any]:
    document = database[FIRINGS].find_one({"_id": firing_id})
    if document is None:
        raise NotFoundError(f"no firing called {firing_id}")
    return document


def find_receipt(database: Any, key: str) -> dict[str, Any] | None:
    return database[RECEIPTS].find_one({"_id": key})


def store_receipt(database: Any, key: str, booking: dict[str, Any]) -> None:
    """Records the outcome of a reservation under its idempotency key.

    The unique _id is what makes a replayed request safe: a second insert fails, and
    the caller returns the stored booking instead of taking more space.
    """
    import contextlib

    from pymongo.errors import DuplicateKeyError

    # A duplicate means two copies of the same request arrived at once; the first
    # one's receipt stands and the second caller reads it back.
    with contextlib.suppress(DuplicateKeyError):
        database[RECEIPTS].insert_one({"_id": key, "booking": booking, "at": datetime.now(UTC)})


def reserve_space(
    database: Any,
    firing_id: str,
    booking: dict[str, Any],
    *,
    max_litres_per_member: float,
) -> dict[str, Any]:
    """Takes `booking['litres']` out of a firing, or explains why it could not.

    One round trip in the happy case. Only when the update matches nothing does the
    code read the firing back, and then purely to choose the right message.
    """
    litres = float(booking["litres"])
    if litres > max_litres_per_member:
        raise CapacityError(
            f"members may book up to {max_litres_per_member:g} litres in one firing"
        )

    result = database[FIRINGS].update_one(
        {
            "_id": firing_id,
            "status": "open",
            "bookings.member": {"$ne": booking["member"]},
            "remaining_litres": {"$gte": litres},
        },
        {
            "$inc": {"booked_litres": litres, "remaining_litres": -litres},
            "$push": {"bookings": booking},
        },
    )
    if result.matched_count == 1:
        return booking

    firing = get_firing(database, firing_id)
    if firing["status"] != "open":
        raise ConflictError(
            f"this firing is {firing['status']}, so the shelves are no longer being filled"
        )
    if any(entry["member"] == booking["member"] for entry in firing["bookings"]):
        raise ConflictError(
            f"{booking['member']} already has space in this firing; cancel it first to change it"
        )
    remaining = float(firing["remaining_litres"])
    raise CapacityError(
        f"only {remaining:g} litres left in this firing, and {litres:g} were asked for"
    )


def cancel_booking(database: Any, reference: str) -> dict[str, Any]:
    """Releases space. The `$pull` and the `$inc` are one update, so capacity can
    never drift away from the bookings that justify it."""
    firing = database[FIRINGS].find_one({"bookings.reference": reference})
    if firing is None:
        raise NotFoundError(f"no booking with reference {reference}")
    booking = next(entry for entry in firing["bookings"] if entry["reference"] == reference)
    if firing["status"] not in {"open", "loading"}:
        raise ConflictError(f"this firing is {firing['status']}; ring the studio instead")

    result = database[FIRINGS].update_one(
        {"_id": firing["_id"], "bookings.reference": reference},
        {
            "$pull": {"bookings": {"reference": reference}},
            "$inc": {
                "booked_litres": -float(booking["litres"]),
                "remaining_litres": float(booking["litres"]),
            },
        },
    )
    if result.modified_count != 1:  # pragma: no cover - needs a real race
        raise ConflictError("the booking was cancelled by somebody else a moment ago")
    return booking


def list_glazes(
    database: Any,
    *,
    cone: str | None = None,
    finish: str | None = None,
    food_safe: bool | None = None,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[dict[str, Any]], int]:
    query: dict[str, Any] = {}
    if cone:
        query["cones"] = cone
    if finish:
        query["finish"] = finish
    if food_safe is not None:
        query["food_safe"] = food_safe
    total = database[GLAZES].count_documents(query)
    cursor = database[GLAZES].find(query).sort("_id", 1).skip(offset).limit(limit)
    return (list(cursor), total)


def get_glaze(database: Any, glaze_id: str) -> dict[str, Any]:
    document = database[GLAZES].find_one({"_id": glaze_id})
    if document is None:
        raise NotFoundError(f"no glaze called {glaze_id}")
    return document


def kiln_load(database: Any, *, real_server: bool = True) -> list[dict[str, Any]]:
    """Utilisation by week and kiln.

    On a real server the database does the work: `$dateTrunc` puts each firing in its
    trading week and `$group` adds capacity against what members have booked.
    mongomock implements neither operator, so the laptop path groups the same rows in
    Python. A marked test runs both against one dataset and asserts they agree, which
    is the only way a fallback like this stays honest.
    """
    if not real_server:
        return _kiln_load_in_python(database)
    pipeline: list[dict[str, Any]] = [
        {"$match": {"status": {"$ne": "cancelled"}}},
        {
            "$group": {
                "_id": {
                    "week": {
                        "$dateTrunc": {
                            "date": "$starts_at",
                            "unit": "week",
                            "startOfWeek": "monday",
                        }
                    },
                    "kiln_id": "$kiln_id",
                },
                "firings": {"$sum": 1},
                "booked_litres": {"$sum": "$booked_litres"},
                "capacity_litres": {"$sum": "$capacity_litres"},
            }
        },
        {
            "$project": {
                "_id": 0,
                "week_starting": {"$dateToString": {"date": "$_id.week", "format": "%Y-%m-%d"}},
                "kiln_id": "$_id.kiln_id",
                "firings": 1,
                "booked_litres": 1,
                "capacity_litres": 1,
                "utilisation": {
                    "$round": [
                        {"$divide": ["$booked_litres", {"$max": ["$capacity_litres", 1]}]},
                        3,
                    ]
                },
            }
        },
        {"$sort": {"week_starting": 1, "kiln_id": 1}},
    ]
    return list(database[FIRINGS].aggregate(pipeline))


def _kiln_load_in_python(database: Any) -> list[dict[str, Any]]:
    """The mongomock path: the same grouping, done here."""
    from collections import defaultdict

    buckets: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"firings": 0.0, "booked_litres": 0.0, "capacity_litres": 0.0}
    )
    for firing in database[FIRINGS].find({"status": {"$ne": "cancelled"}}):
        starts_at = firing["starts_at"]
        monday = starts_at - timedelta(days=starts_at.weekday())
        key = (monday.strftime("%Y-%m-%d"), firing["kiln_id"])
        buckets[key]["firings"] += 1
        buckets[key]["booked_litres"] += float(firing["booked_litres"])
        buckets[key]["capacity_litres"] += float(firing["capacity_litres"])
    rows = [
        {
            "week_starting": week,
            "kiln_id": kiln_id,
            "firings": int(values["firings"]),
            "booked_litres": values["booked_litres"],
            "capacity_litres": values["capacity_litres"],
            "utilisation": round(values["booked_litres"] / max(values["capacity_litres"], 1), 3),
        }
        for (week, kiln_id), values in buckets.items()
    ]
    return sorted(rows, key=lambda row: (row["week_starting"], row["kiln_id"]))

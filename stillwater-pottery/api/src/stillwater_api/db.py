"""MongoDB: schema validators, indexes and the seeded studio diary.

There is no Mongo server on a laptop by default, so `make_client` falls back to
mongomock. Everything that needs a real server — `$jsonSchema` validation, index
plans from `explain`, aggregation on arrays, concurrent updates — is marked with the
``mongo`` pytest marker and skipped unless MONGO_URL is set. CI sets it.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from .config import Settings
from .contract import Contract
from .glazes import build_library

logger = logging.getLogger(__name__)

FIRINGS = "firings"
GLAZES = "glazes"
RECEIPTS = "receipts"

FIRING_SCHEMA: dict[str, Any] = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "_id",
            "kiln_id",
            "type",
            "cone",
            "status",
            "starts_at",
            "capacity_litres",
            "booked_litres",
            "remaining_litres",
            "bookings",
        ],
        "properties": {
            "_id": {"bsonType": "string"},
            "kiln_id": {"bsonType": "string"},
            "type": {"enum": ["bisque", "glaze", "stoneware"]},
            "cone": {"bsonType": "string"},
            "status": {"enum": ["open", "loading", "firing", "cooling", "done", "cancelled"]},
            "starts_at": {"bsonType": "date"},
            "capacity_litres": {"bsonType": ["double", "int"], "minimum": 1},
            "booked_litres": {"bsonType": ["double", "int"], "minimum": 0},
            "remaining_litres": {"bsonType": ["double", "int"], "minimum": 0},
            "bookings": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["reference", "member", "litres", "pieces", "booked_at"],
                    "properties": {
                        "reference": {"bsonType": "string"},
                        "member": {"bsonType": "string", "pattern": "^SW-[0-9]{4}$"},
                        # MongoDB follows draft-4 here: exclusiveMinimum is a flag
                        # on minimum, not a value of its own.
                        "litres": {
                            "bsonType": ["double", "int"],
                            "minimum": 0,
                            "exclusiveMinimum": True,
                        },
                        "pieces": {"bsonType": "int", "minimum": 1},
                    },
                },
            },
        },
    }
}


def make_client(settings: Settings) -> Any:
    """A real client when MONGO_URL is set, mongomock otherwise."""
    if settings.has_real_mongo:
        from pymongo import MongoClient

        return MongoClient(
            settings.mongo_url, serverSelectionTimeoutMS=3000, uuidRepresentation="standard"
        )
    import mongomock

    return mongomock.MongoClient()


def ensure_schema(database: Any, *, real_server: bool) -> None:
    """Creates the collections with their validators and the indexes they need.

    mongomock accepts neither `$jsonSchema` nor `explain`, so on a laptop the
    validators are skipped and the rules are enforced by Pydantic and the service
    layer alone. That difference is the reason the marked tests exist.
    """
    names = set(database.list_collection_names())
    if real_server:
        if FIRINGS not in names:
            database.create_collection(FIRINGS, validator=FIRING_SCHEMA)
        else:
            database.command({"collMod": FIRINGS, "validator": FIRING_SCHEMA})
    elif FIRINGS not in names:
        database.create_collection(FIRINGS)

    database[FIRINGS].create_index([("starts_at", 1), ("kiln_id", 1)], name="diary")
    database[FIRINGS].create_index([("status", 1), ("cone", 1)], name="open_by_cone")
    # One booking per member per firing, enforced by the database rather than by a
    # read-then-write in the service.
    database[FIRINGS].create_index([("_id", 1), ("bookings.member", 1)], name="member_in_firing")
    # Not unique: an empty `bookings` array indexes as `undefined`, so a unique index
    # here would make the second firing with no bookings a duplicate. Uniqueness of a
    # reference comes from how it is generated, and idempotency from `receipts._id`.
    database[FIRINGS].create_index([("bookings.reference", 1)], name="booking_reference")
    database[GLAZES].create_index([("cones", 1), ("finish", 1)], name="by_cone_finish")
    database[GLAZES].create_index([("food_safe", 1)], name="food_safe")


def seed(
    database: Any, contract: Contract, *, weeks: int = 6, start: datetime | None = None
) -> None:
    """Fills the diary with a term's firings and the whole glaze catalogue.

    Deterministic: the same start date gives the same diary, so the website's demo
    data and the API's seeded data can be compared row for row.
    """
    database[GLAZES].delete_many({})
    database[GLAZES].insert_many([glaze.to_document() for glaze in build_library()])

    database[FIRINGS].delete_many({})
    base = start or datetime(2027, 1, 11, 9, 0, tzinfo=UTC)
    documents: list[dict[str, Any]] = []
    rota = (
        ("beatrice", "bisque", "06", 0),
        ("walter", "glaze", "6", 2),
        ("nook", "glaze", "6", 3),
        ("walter", "stoneware", "9", 4),
    )
    for week in range(weeks):
        for kiln_id, firing_type, cone, weekday in rota:
            kiln = contract.kiln(kiln_id)
            starts_at = base + timedelta(weeks=week, days=weekday)
            documents.append(
                {
                    "_id": f"{kiln_id}-{starts_at:%Y%m%d}",
                    "kiln_id": kiln_id,
                    "type": firing_type,
                    "cone": cone,
                    "status": "open" if week > 0 else "loading",
                    "starts_at": starts_at,
                    "capacity_litres": float(kiln.capacity_litres),
                    "booked_litres": 0.0,
                    "remaining_litres": float(kiln.capacity_litres),
                    "bookings": [],
                }
            )
    database[FIRINGS].insert_many(documents)
    logger.info("seeded %d firings and the glaze library", len(documents))

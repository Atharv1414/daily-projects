"""MongoDB connection, $jsonSchema validators, indexes and versioned migrations.

Collections
  slots    one document per repairer per half hour. The booking lives inside it, so taking a
           bench is a single atomic update and no second document can disagree with it
  repairs  the ledger: one document per thing that reached a bench, whatever happened to it
  meta     schema version
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import CollectionInvalid

from .catalogue import BY_ID, SKILLS
from .config import Settings

log = logging.getLogger(__name__)

ISO_DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
OUTCOMES = ("fixed", "advice", "beyond")
SLOT_STATUSES = ("open", "booked", "mending", "done")

VALIDATORS: dict[str, dict] = {
    "slots": {
        "bsonType": "object",
        "required": ["session", "start", "repairer", "skills", "flex", "status", "booking"],
        "properties": {
            "session": {"bsonType": "string", "pattern": ISO_DATE},
            "start": {"bsonType": "string", "pattern": r"^[0-9]{2}:[0-9]{2}$"},
            "skills": {
                "bsonType": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {"enum": list(SKILLS)},
            },
            "flex": {"bsonType": "int", "minimum": 1},
            "status": {"enum": list(SLOT_STATUSES)},
            "booking": {"bsonType": ["object", "null"]},
        },
        # An open bench has nobody at it, and every other bench has somebody.
        "oneOf": [
            {"properties": {"status": {"enum": ["open"]}, "booking": {"bsonType": "null"}}},
            {
                "properties": {
                    "status": {"enum": ["booked", "mending", "done"]},
                    "booking": {
                        "bsonType": "object",
                        "required": ["ref", "token_hash", "item", "part", "name"],
                    },
                }
            },
        ],
    },
    "repairs": {
        "bsonType": "object",
        "required": ["date", "item", "part", "outcome", "repairer", "note", "words"],
        "properties": {
            "date": {"bsonType": "string", "pattern": ISO_DATE},
            "item": {"enum": list(BY_ID)},
            "outcome": {"enum": list(OUTCOMES)},
            "words": {"bsonType": "array", "items": {"bsonType": "string"}},
        },
    },
}


def connect(settings: Settings) -> Database:
    """A real MongoDB database, or an in-memory mongomock one when MONGO_URL is unset."""
    if settings.in_memory:
        import mongomock  # dev dependency: only needed for the in-memory demo and tests

        return mongomock.MongoClient(tz_aware=True)[settings.database]
    from pymongo import MongoClient

    client: MongoClient = MongoClient(
        settings.mongo_url, serverSelectionTimeoutMS=5000, tz_aware=True
    )
    return client[settings.database]


def is_real_mongo(db: Database) -> bool:
    return type(db).__module__.startswith("pymongo")


def _create_collections(db: Database) -> None:
    for name, schema in VALIDATORS.items():
        # mongomock has no $jsonSchema; Pydantic still validates every request.
        options = {"validator": {"$jsonSchema": schema}} if is_real_mongo(db) else {}
        try:
            db.create_collection(name, **options)
        except CollectionInvalid:
            if options:
                db.command("collMod", name, **options)


def _indexes(db: Database) -> None:
    # The booking query: equality on day, skill and status, then already in the order we take them.
    db.slots.create_index(
        [
            ("session", ASCENDING),
            ("skills", ASCENDING),
            ("status", ASCENDING),
            ("flex", ASCENDING),
            ("start", ASCENDING),
            ("_id", ASCENDING),
        ],
        name="take_a_bench",
    )
    # Refs and idempotency keys are unique among slots that have a booking.
    has_booking = {"booking.ref": {"$type": "string"}}
    db.slots.create_index(
        "booking.ref", name="ticket", unique=True, partialFilterExpression=has_booking
    )
    db.slots.create_index(
        "booking.key", name="once", unique=True, partialFilterExpression=has_booking
    )
    db.repairs.create_index(
        [("item", ASCENDING), ("part", ASCENDING), ("date", DESCENDING), ("_id", DESCENDING)],
        name="by_part",
    )
    db.repairs.create_index([("date", DESCENDING), ("_id", DESCENDING)], name="newest")
    db.repairs.create_index([("words", ASCENDING), ("date", DESCENDING)], name="search")


MIGRATIONS: dict[int, Callable[[Database], None]] = {1: _create_collections, 2: _indexes}
SCHEMA_VERSION = max(MIGRATIONS)


def migrate(db: Database) -> int:
    """Brings the database up to SCHEMA_VERSION. Safe to run on every start."""
    meta = db.meta.find_one({"_id": "schema"}) or {"version": 0}
    for step in range(int(meta["version"]) + 1, SCHEMA_VERSION + 1):
        MIGRATIONS[step](db)
        db.meta.update_one({"_id": "schema"}, {"$set": {"version": step}}, upsert=True)
        log.info("migrated", extra={"fields": {"schema_version": step}})
    return SCHEMA_VERSION

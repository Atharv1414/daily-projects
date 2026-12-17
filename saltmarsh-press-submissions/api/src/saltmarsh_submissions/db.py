"""MongoDB connection, $jsonSchema validators, indexes and versioned migrations.

Collections
  windows       one per submission window, with a `received` counter that only a
                conditional update can move, so a window can never take more than its cap
  submissions   the manuscript as readers see it: no author name or email at all
  authors       the private half: name, email and the hashed status token, keyed by ref
  readers       readers and editors, by hashed token
  idempotency   responses to POSTs, keyed by the client's Idempotency-Key, expiring
  events        an append-only audit trail of status changes
  meta          schema version
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import CollectionInvalid

from .config import Settings
from .workflow import STATUSES

log = logging.getLogger(__name__)

ISO_DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"

VALIDATORS: dict[str, dict] = {
    "windows": {
        "bsonType": "object",
        "required": ["name", "opens", "closes", "cap", "received", "room", "genres"],
        "properties": {
            "opens": {"bsonType": "string", "pattern": ISO_DATE},
            "closes": {"bsonType": "string", "pattern": ISO_DATE},
            "cap": {"bsonType": "int", "minimum": 1},
            "received": {"bsonType": "int", "minimum": 0},
            # cap − received, kept alongside so "has room" is a plain indexed comparison
            # that the claim can test and decrement in one update.
            "room": {"bsonType": "int", "minimum": 0},
            "genres": {"bsonType": "array", "minItems": 1},
        },
    },
    "submissions": {
        "bsonType": "object",
        "required": ["window", "title", "genre", "words", "pitch", "opening", "status", "reads"],
        "properties": {
            "words": {"bsonType": "int", "minimum": 20000, "maximum": 200000},
            "status": {"enum": list(STATUSES)},
            "reads": {"bsonType": "array", "maxItems": 3},
            "read_by": {"bsonType": "array"},
        },
    },
    "authors": {"bsonType": "object", "required": ["name", "email", "token_hash"]},
    "readers": {"bsonType": "object", "required": ["name", "role", "token_hash"]},
}

SCHEMA_VERSION = 2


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
    # The claim query: readable manuscripts in priority, then arrival, order.
    db.submissions.create_index(
        [("status", ASCENDING), ("priority", ASCENDING), ("received_at", ASCENDING)],
        name="queue",
    )
    db.submissions.create_index([("window", ASCENDING), ("genre", ASCENDING)], name="window_genre")
    db.submissions.create_index([("consensus", DESCENDING)], name="consensus")
    db.submissions.create_index([("lease.reader", ASCENDING)], name="lease_holder", sparse=True)
    db.authors.create_index(
        [("window", ASCENDING), ("email", ASCENDING), ("title_key", ASCENDING)],
        unique=True,
        name="one_book_per_author_per_window",
    )
    db.readers.create_index("token_hash", unique=True, name="token")
    db.idempotency.create_index("created", expireAfterSeconds=24 * 3600, name="expire")
    db.events.create_index([("ref", ASCENDING), ("at", ASCENDING)], name="by_ref")


def _v2_priority(db: Database) -> None:
    """v2 added `priority` so tiebreak reads jump the queue; backfill old documents."""
    db.submissions.update_many({"priority": {"$exists": False}}, {"$set": {"priority": 1}})


MIGRATIONS: dict[int, Callable[[Database], None]] = {
    1: lambda db: (_create_collections(db), _indexes(db)),
    2: _v2_priority,
}


def migrate(db: Database) -> int:
    """Brings the database up to SCHEMA_VERSION. Safe to run on every start."""
    meta = db.meta.find_one({"_id": "schema"}) or {"version": 0}
    version = int(meta["version"])
    for step in range(version + 1, SCHEMA_VERSION + 1):
        MIGRATIONS[step](db)
        db.meta.update_one({"_id": "schema"}, {"$set": {"version": step}}, upsert=True)
        log.info("migrated", extra={"fields": {"schema_version": step}})
    return SCHEMA_VERSION

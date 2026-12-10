"""MongoDB connection, $jsonSchema validators, indexes and versioned migrations.

Collections
  varieties   one document per variety: growing notes, calendar, how its seed looks
  batches     one harvest of seed from one garden. `parent` points to the batch it was grown
              from, which makes the collection a forest: one tree per variety
  loans       packets lent to a member in one season, each naming the batch it came from
  allowances  one counter per member and season, changed only by conditional updates
  members     card hash, display name, garden

Dates are ISO strings: they sort like dates and behave the same in mongomock.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import CollectionInvalid

from .config import Settings

log = logging.getLogger(__name__)

ISO_DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
BATCH_STATUS = ["shelf", "quarantine", "rejected"]

VALIDATORS: dict[str, dict] = {
    "varieties": {
        "bsonType": "object",
        "required": ["name", "crop", "pollination", "isolation_m", "min_plants", "half_life"],
        "properties": {
            "pollination": {"enum": ["self", "insect", "wind"]},
            "isolation_m": {"bsonType": "int", "minimum": 0},
            "min_plants": {"bsonType": "int", "minimum": 1},
            "half_life": {"bsonType": ["int", "double"], "minimum": 0.5},
        },
    },
    "batches": {
        "bsonType": "object",
        "required": ["variety", "parent", "generation", "harvested", "packets", "status", "tests"],
        "properties": {
            "parent": {"bsonType": ["string", "null"]},
            "generation": {"bsonType": "int", "minimum": 0},
            "harvested": {"bsonType": "string", "pattern": ISO_DATE},
            # The rule that makes lending the last packet twice impossible.
            "packets": {"bsonType": "int", "minimum": 0},
            "status": {"enum": BATCH_STATUS},
            "tests": {"bsonType": "array"},
        },
    },
    "loans": {
        "bsonType": "object",
        "required": ["member", "season", "lent_on", "lines"],
        "properties": {
            "season": {"bsonType": "int"},
            "lent_on": {"bsonType": "string", "pattern": ISO_DATE},
            "lines": {"bsonType": "array", "minItems": 1},
        },
    },
    "allowances": {
        "bsonType": "object",
        "required": ["used"],
        "properties": {"used": {"bsonType": "int", "minimum": 0}},
    },
    "members": {"bsonType": "object", "required": ["name", "garden", "card_hash", "role"]},
}


def connect(settings: Settings) -> Database:
    """A real MongoDB database, or an in-memory mongomock one when MONGO_URL is unset."""
    if settings.in_memory:
        import mongomock  # dev dependency: only needed for the in-memory demo and tests

        return mongomock.MongoClient()[settings.database]
    from pymongo import MongoClient

    client: MongoClient = MongoClient(settings.mongo_url, serverSelectionTimeoutMS=5000)
    return client[settings.database]


def is_real_mongo(db: Database) -> bool:
    return type(db).__module__.startswith("pymongo")


def _v1_collections(db: Database) -> None:
    for name, schema in VALIDATORS.items():
        # mongomock has no $jsonSchema; Pydantic still validates every request.
        options = {"validator": {"$jsonSchema": schema}} if is_real_mongo(db) else {}
        try:
            db.create_collection(name, **options)
        except CollectionInvalid:
            if options:
                db.command("collMod", name, **options)


def _v2_indexes(db: Database) -> None:
    # One create_index per index: mongomock's create_indexes drops partialFilterExpression.
    #
    # Lending asks for "shelf batches of this variety, newest first". Partial, because most
    # batches in an old library are empty and never need to be looked at again.
    db.batches.create_index(
        [("variety", ASCENDING), ("status", ASCENDING), ("harvested", DESCENDING)],
        name="lendable",
        partialFilterExpression={"packets": {"$gt": 0}},
    )
    # $graphLookup follows parent -> children with one index seek per level.
    db.batches.create_index([("parent", ASCENDING)], name="children")
    db.batches.create_index([("variety", ASCENDING), ("harvested", ASCENDING)], name="history")
    # A packet can be returned once. The batch document is the record of that.
    db.batches.create_index(
        [("loan", ASCENDING), ("variety", ASCENDING)],
        name="one_return_per_packet",
        unique=True,
        partialFilterExpression={"loan": {"$exists": True}},
    )
    db.loans.create_index([("member", ASCENDING), ("season", DESCENDING)], name="by_member")
    db.loans.create_index(
        [("member", ASCENDING), ("idempotency_key", ASCENDING)],
        name="idempotency",
        unique=True,
        partialFilterExpression={"idempotency_key": {"$exists": True}},
    )
    db.members.create_index([("card_hash", ASCENDING)], name="card", unique=True)
    db.varieties.create_index([("crop", ASCENDING)], name="crop")


MIGRATIONS: list[tuple[int, str, Callable[[Database], None]]] = [
    (1, "collections and validators", _v1_collections),
    (2, "lending, lineage and idempotency indexes", _v2_indexes),
]


def migrate(db: Database) -> int:
    """Applies migrations newer than the stored schema version. Safe to run repeatedly."""
    meta = db.meta.find_one({"_id": "schema"}) or {"version": 0}
    current = int(meta["version"])
    for version, description, step in MIGRATIONS:
        if version <= current:
            continue
        log.info("migrating", extra={"to_version": version, "step": description})
        step(db)
        db.meta.update_one({"_id": "schema"}, {"$set": {"version": version}}, upsert=True)
        current = version
    return current


def prepare(db: Database, settings: Settings) -> None:
    migrate(db)
    if settings.seed_on_start and db.varieties.estimated_document_count() == 0:
        from .seed import seed_database

        seed_database(db, settings.seed, settings.current_date())

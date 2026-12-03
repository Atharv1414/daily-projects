"""MongoDB connection, $jsonSchema validators, indexes and versioned migrations.

Dates are stored as ISO strings (YYYY-MM-DD). They sort correctly as strings, so range
queries and indexes behave exactly like dates, and the same documents work unchanged in
mongomock for the offline demo and tests.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from pymongo import ASCENDING, IndexModel
from pymongo.database import Database
from pymongo.errors import CollectionInvalid

from .catalogue import Category
from .config import Settings

log = logging.getLogger(__name__)

SCHEMA_VERSION = 2
ISO_DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"

VALIDATORS: dict[str, dict | None] = {
    "batches": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "sku",
                "category",
                "quantity",
                "initial_quantity",
                "best_before",
                "usable_until",
                "received_on",
                "grams",
            ],
            "properties": {
                "category": {"enum": [c.value for c in Category]},
                # The invariant that makes overselling impossible: stock never goes negative.
                "quantity": {"bsonType": "int", "minimum": 0},
                "initial_quantity": {"bsonType": "int", "minimum": 1},
                "best_before": {"bsonType": "string", "pattern": ISO_DATE},
                "usable_until": {"bsonType": "string", "pattern": ISO_DATE},
                "grams": {"bsonType": "int", "minimum": 1},
            },
        }
    },
    "vouchers": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "agency",
                "household_ref",
                "issued_on",
                "expires_on",
                "status",
                "adults",
                "children",
                "diets",
            ],
            "properties": {
                "status": {"enum": ["issued", "redeemed", "void"]},
                "adults": {"bsonType": "int", "minimum": 1, "maximum": 10},
                "children": {"bsonType": "int", "minimum": 0, "maximum": 10},
                "diets": {"bsonType": "array", "items": {"bsonType": "string"}},
            },
        }
    },
    "parcels": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["voucher", "household_ref", "status", "packed_on", "lines", "people"],
            "properties": {
                "status": {"enum": ["packed", "collected", "cancelled"]},
                "people": {"bsonType": "int", "minimum": 1},
                "lines": {"bsonType": "array"},
            },
        }
    },
    "donations": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["source", "donor", "received_on", "items", "grams"],
            "properties": {
                "source": {"enum": ["supermarket", "church", "school", "public", "business"]},
                "items": {"bsonType": "int", "minimum": 0},
            },
        }
    },
    "writeoffs": None,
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


def _create(db: Database, name: str, validator: dict | None) -> None:
    if not is_real_mongo(db):
        validator = None  # mongomock has no $jsonSchema; Pydantic still validates every write
    try:
        if validator is None:
            db.create_collection(name)
        else:
            db.create_collection(name, validator=validator, validationLevel="strict")
    except CollectionInvalid:
        if validator is not None:
            db.command("collMod", name, validator=validator, validationLevel="strict")


def _v1_collections(db: Database) -> None:
    for name, validator in VALIDATORS.items():
        _create(db, name, validator)


def _v2_indexes(db: Database) -> None:
    db.batches.create_indexes(
        [
            # First-expiry-first-out: equality on category, then range + sort on usable_until.
            # Partial, so emptied batches (most of them, over time) cost nothing to skip.
            IndexModel(
                [("category", ASCENDING), ("usable_until", ASCENDING), ("_id", ASCENDING)],
                name="fefo",
                partialFilterExpression={"quantity": {"$gt": 0}},
            ),
            IndexModel([("donation_id", ASCENDING)], name="by_donation"),
        ]
    )
    db.donations.create_indexes(
        [
            IndexModel(
                [("idempotency_key", ASCENDING)],
                name="idempotency",
                unique=True,
                sparse=True,  # donations without a key are not indexed at all
            ),
            IndexModel([("received_on", ASCENDING)], name="by_day"),
        ]
    )
    db.vouchers.create_indexes(
        [IndexModel([("household_ref", ASCENDING), ("redeemed_on", ASCENDING)], name="household")]
    )
    db.parcels.create_indexes(
        [
            IndexModel([("packed_on", ASCENDING)], name="by_day"),
            IndexModel([("voucher", ASCENDING)], name="one_per_voucher", unique=True),
        ]
    )
    db.writeoffs.create_indexes([IndexModel([("written_off_on", ASCENDING)], name="by_day")])


MIGRATIONS: list[tuple[int, str, Callable[[Database], None]]] = [
    (1, "collections and validators", _v1_collections),
    (2, "FEFO, idempotency and reporting indexes", _v2_indexes),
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
    if settings.seed_on_start and db.batches.estimated_document_count() == 0:
        from .seed import seed_database

        seed_database(db, settings.seed, settings.current_date())

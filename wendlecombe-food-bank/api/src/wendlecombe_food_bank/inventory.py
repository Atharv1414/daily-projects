"""Stock: receiving donations idempotently, first-expiry-first-out allocation that can never
oversell, write-offs, and the 'days of cover' shelf view.

Two implementations of the same StockView protocol share the parcel-filling logic:
LiveStock decrements MongoDB with conditional updates; SnapshotStock works on an in-memory
copy (for previews, and for generating months of seed history quickly).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any, Protocol

from pymongo import ASCENDING, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from .catalogue import CATEGORIES, ITEMS_BY_SKU, Category
from .errors import Conflict
from .models import Allocation, Batch, BatchPage, DonationIn, DonationReceipt, Shelf, ShelfCategory

log = logging.getLogger(__name__)

USAGE_WINDOW_DAYS = 28
MAX_ALLOCATION_ATTEMPTS = 50


def iso(d: date) -> str:
    return d.isoformat()


def week_start(d: date) -> str:
    """Monday of the ISO week, stored on documents so weekly reports are a plain $group."""
    return iso(d - timedelta(days=d.weekday()))


def usable_until(sku: str, best_before: date) -> date:
    item = ITEMS_BY_SKU[sku]
    return best_before + timedelta(days=CATEGORIES[item.category].grace_days)


def next_id(db: Database, name: str, prefix: str, width: int = 6) -> str:
    """Atomic, gap-tolerant sequence (one counter document per kind of id)."""
    doc = db.counters.find_one_and_update(
        {"_id": name}, {"$inc": {"value": 1}}, upsert=True, return_document=ReturnDocument.AFTER
    )
    return f"{prefix}{int(doc['value']):0{width}d}"


def shelf_status(days_of_cover: float | None) -> str:
    if days_of_cover is None:
        return "plenty"
    if days_of_cover < 3:
        return "urgent"
    if days_of_cover < 7:
        return "low"
    if days_of_cover < 21:
        return "ok"
    return "plenty"


def to_allocation(batch: dict[str, Any], quantity: int, today: date) -> Allocation:
    best_before = date.fromisoformat(batch["best_before"])
    return Allocation(
        batch_id=batch["_id"],
        sku=batch["sku"],
        name=ITEMS_BY_SKU[batch["sku"]].name,
        quantity=quantity,
        best_before=best_before,
        past_best_before=best_before < today,
    )


class StockView(Protocol):
    def take(self, category: Category, skus: frozenset[str], quantity: int) -> list[Allocation]:
        """Removes up to `quantity` items of the given SKUs, earliest usable-until first."""
        ...


class LiveStock:
    """Allocates against MongoDB. Each decrement is a single conditional update
    (`quantity >= n`), so two packers racing for the last tins cannot both get them."""

    def __init__(self, db: Database, today: date) -> None:
        self.db = db
        self.today = today

    def take(self, category: Category, skus: frozenset[str], quantity: int) -> list[Allocation]:
        taken: list[Allocation] = []
        need = quantity
        for _ in range(MAX_ALLOCATION_ATTEMPTS):
            if need == 0:
                break
            candidates = list(
                self.db.batches.find(
                    {
                        "category": category.value,
                        "quantity": {"$gt": 0},
                        "usable_until": {"$gte": iso(self.today)},
                        "sku": {"$in": sorted(skus)},
                    }
                )
                .sort([("usable_until", ASCENDING), ("_id", ASCENDING)])
                .limit(25)
            )
            if not candidates:
                break
            for batch in candidates:
                n = min(need, int(batch["quantity"]))
                won = self.db.batches.find_one_and_update(
                    {"_id": batch["_id"], "quantity": {"$gte": n}},
                    {"$inc": {"quantity": -n}},
                    return_document=ReturnDocument.AFTER,
                )
                if won is None:
                    continue  # someone else took it first: re-read on the next pass
                taken.append(to_allocation(batch, n, self.today))
                need -= n
                if need == 0:
                    break
        return taken

    def release(self, allocations: Iterable[Allocation]) -> None:
        for a in allocations:
            self.db.batches.update_one({"_id": a.batch_id}, {"$inc": {"quantity": a.quantity}})


class SnapshotStock:
    """An in-memory copy of usable stock. Mutations stay local."""

    def __init__(self, batches: Iterable[dict[str, Any]], today: date) -> None:
        self.today = today
        self.by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for b in batches:
            self.add(b)
        self._sorted = False

    def add(self, batch: dict[str, Any]) -> None:
        self.by_category[batch["category"]].append(batch)
        self._sorted = False

    def _ensure_sorted(self) -> None:
        if not self._sorted:
            for rows in self.by_category.values():
                rows.sort(key=lambda b: (b["usable_until"], b["_id"]))
                # Drop exhausted batches so long simulations stay fast.
                rows[:] = [b for b in rows if b["quantity"] > 0]
            self._sorted = True

    def take(self, category: Category, skus: frozenset[str], quantity: int) -> list[Allocation]:
        self._ensure_sorted()
        today = iso(self.today)
        taken: list[Allocation] = []
        need = quantity
        for batch in self.by_category.get(category.value, []):
            if need == 0:
                break
            if batch["quantity"] <= 0 or batch["usable_until"] < today or batch["sku"] not in skus:
                continue
            n = min(need, batch["quantity"])
            batch["quantity"] -= n
            taken.append(to_allocation(batch, n, self.today))
            need -= n
        return taken

    def expire(self, today: date) -> list[dict[str, Any]]:
        """Removes and returns batches that are past their usable-until date with stock left."""
        self._ensure_sorted()
        cutoff = iso(today)
        expired = []
        for rows in self.by_category.values():
            for b in rows:
                if b["quantity"] > 0 and b["usable_until"] < cutoff:
                    expired.append(b)
        return expired


def payload_hash(payload: DonationIn) -> str:
    canonical = json.dumps(payload.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def build_batches(payload: DonationIn, today: date) -> tuple[list[dict[str, Any]], list[str]]:
    """Merges duplicate lines and drops anything already past the policy limit."""
    merged: dict[tuple[str, date], int] = defaultdict(int)
    for line in payload.lines:
        merged[(line.sku, line.best_before)] += line.quantity
    batches: list[dict[str, Any]] = []
    rejected: list[str] = []
    for (sku, best_before), quantity in sorted(merged.items()):
        item = ITEMS_BY_SKU[sku]
        limit = usable_until(sku, best_before)
        if limit < today:
            grace = CATEGORIES[item.category].grace_days
            rejected.append(
                f"{quantity} x {item.name}: best before {best_before:%d %b %Y} is beyond the "
                f"{grace}-day limit for {CATEGORIES[item.category].label.lower()}"
            )
            continue
        batches.append(
            {
                "sku": sku,
                "category": item.category.value,
                "quantity": quantity,
                "initial_quantity": quantity,
                "best_before": iso(best_before),
                "usable_until": iso(limit),
                "received_on": iso(today),
                "grams": item.grams,
            }
        )
    return batches, rejected


class Inventory:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ---- donations ------------------------------------------------------------------------

    def receive(
        self, payload: DonationIn, today: date, idempotency_key: str | None = None
    ) -> DonationReceipt:
        digest = payload_hash(payload)
        if idempotency_key:
            existing = self.db.donations.find_one({"idempotency_key": idempotency_key})
            if existing is not None:
                return self._replay(existing, digest, payload, today)
        batches, rejected = build_batches(payload, today)
        donation_id = next_id(self.db, "donation", "D", 5)
        doc = {
            "_id": donation_id,
            "source": payload.source,
            "donor": payload.donor,
            "received_on": iso(today),
            "week": week_start(today),
            "items": sum(b["quantity"] for b in batches),
            "grams": sum(b["quantity"] * b["grams"] for b in batches),
            "rejected": rejected,
            "payload_hash": digest,
            "state": "receiving",
        }
        if idempotency_key:
            doc["idempotency_key"] = idempotency_key
        try:
            # The donation document is written first: the unique idempotency index makes a
            # concurrent retry with the same key fail here, before any stock is added.
            self.db.donations.insert_one(doc)
        except DuplicateKeyError:
            existing = self.db.donations.find_one({"idempotency_key": idempotency_key})
            return self._replay(existing or doc, digest, payload, today)
        self._insert_batches(donation_id, batches)
        self.db.donations.update_one({"_id": donation_id}, {"$set": {"state": "received"}})
        log.info("donation received", extra={"donation": donation_id, "items": doc["items"]})
        return self._receipt(doc)

    def _insert_batches(self, donation_id: str, batches: list[dict[str, Any]]) -> None:
        for b in batches:
            b["_id"] = next_id(self.db, "batch", "B")
            b["donation_id"] = donation_id
        if batches:
            self.db.batches.insert_many(batches)

    def _replay(
        self, existing: dict[str, Any], digest: str, payload: DonationIn, today: date
    ) -> DonationReceipt:
        if existing.get("payload_hash") != digest:
            raise Conflict("this Idempotency-Key was already used for a different donation")
        if existing.get("state") == "receiving":
            # A previous attempt stopped between writing the donation and its stock: repair it.
            self.db.batches.delete_many({"donation_id": existing["_id"]})
            batches, _ = build_batches(payload, date.fromisoformat(existing["received_on"]))
            self._insert_batches(existing["_id"], batches)
            self.db.donations.update_one({"_id": existing["_id"]}, {"$set": {"state": "received"}})
        return self._receipt(existing, replayed=True)

    @staticmethod
    def _receipt(doc: dict[str, Any], replayed: bool = False) -> DonationReceipt:
        return DonationReceipt(
            id=doc["_id"],
            received_on=date.fromisoformat(doc["received_on"]),
            source=doc["source"],
            donor=doc["donor"],
            items=doc["items"],
            kilograms=round(doc["grams"] / 1000, 2),
            rejected=doc.get("rejected", []),
            replayed=replayed,
        )

    # ---- stock queries --------------------------------------------------------------------

    def batches(
        self,
        today: date,
        category: Category | None = None,
        expiring_within_days: int | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> BatchPage:
        query: dict[str, Any] = {"quantity": {"$gt": 0}, "usable_until": {"$gte": iso(today)}}
        if category is not None:
            query["category"] = category.value
        if expiring_within_days is not None:
            query["usable_until"]["$lte"] = iso(today + timedelta(days=expiring_within_days))
        total = self.db.batches.count_documents(query)
        cursor = (
            self.db.batches.find(query)
            .sort([("usable_until", ASCENDING), ("_id", ASCENDING)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        items = []
        for b in cursor:
            until = date.fromisoformat(b["usable_until"])
            items.append(
                Batch(
                    id=b["_id"],
                    sku=b["sku"],
                    name=ITEMS_BY_SKU[b["sku"]].name,
                    category=Category(b["category"]),
                    quantity=b["quantity"],
                    best_before=date.fromisoformat(b["best_before"]),
                    usable_until=until,
                    days_left=(until - today).days,
                )
            )
        return BatchPage(items=items, total=total, page=page, page_size=page_size)

    def snapshot(self, today: date) -> SnapshotStock:
        rows = self.db.batches.find({"quantity": {"$gt": 0}, "usable_until": {"$gte": iso(today)}})
        return SnapshotStock(rows, today)

    def shelf(self, today: date) -> Shelf:
        units: dict[str, int] = defaultdict(int)
        for row in self.db.batches.aggregate(
            [
                {"$match": {"quantity": {"$gt": 0}, "usable_until": {"$gte": iso(today)}}},
                {"$group": {"_id": "$category", "units": {"$sum": "$quantity"}}},
            ]
        ):
            units[row["_id"]] = int(row["units"])
        since = iso(today - timedelta(days=USAGE_WINDOW_DAYS))
        used: dict[str, int] = defaultdict(int)
        for row in self.db.parcels.aggregate(
            [
                {
                    "$match": {
                        "packed_on": {"$gte": since, "$lt": iso(today)},
                        "status": {"$ne": "cancelled"},
                    }
                },
                {"$unwind": "$lines"},
                {"$group": {"_id": "$lines.category", "packed": {"$sum": "$lines.packed"}}},
            ]
        ):
            used[row["_id"]] = int(row["packed"])
        categories = []
        for category, info in CATEGORIES.items():
            daily = used[category.value] / USAGE_WINDOW_DAYS
            cover = round(units[category.value] / daily, 1) if daily > 0 else None
            categories.append(
                ShelfCategory(
                    category=category,
                    label=info.label,
                    units=units[category.value],
                    daily_use=round(daily, 1),
                    days_of_cover=cover,
                    status=shelf_status(cover),  # type: ignore[arg-type]
                    hint=info.shelf_hint,
                )
            )
        needs = sorted(
            (c for c in categories if c.status in ("urgent", "low")),
            key=lambda c: c.days_of_cover if c.days_of_cover is not None else 1e9,
        )
        return Shelf(as_of=today, categories=categories, needs=needs)

    # ---- write-offs -----------------------------------------------------------------------

    def write_off_expired(self, today: date) -> int:
        """Moves stock past its usable-until date out of the shelves into the waste log."""
        count = 0
        for b in self.db.batches.find(
            {"quantity": {"$gt": 0}, "usable_until": {"$lt": iso(today)}}
        ):
            won = self.db.batches.find_one_and_update(
                {"_id": b["_id"], "quantity": b["quantity"]}, {"$set": {"quantity": 0}}
            )
            if won is None:
                continue  # changed under us; the next run will pick it up
            self.db.writeoffs.insert_one(
                {
                    "batch_id": b["_id"],
                    "sku": b["sku"],
                    "category": b["category"],
                    "quantity": b["quantity"],
                    "grams": b["quantity"] * b["grams"],
                    "written_off_on": iso(today),
                    "week": week_start(today),
                    "reason": "past usable-until date",
                }
            )
            count += 1
        return count

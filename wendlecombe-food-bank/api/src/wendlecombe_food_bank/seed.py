"""Seeded, deterministic history: twelve weeks of donations, referrals, parcels and
write-offs, simulated day by day with the same parcel-filling code the API uses.

The simulation runs on an in-memory SnapshotStock (thousands of allocations would be slow
through mongomock), then bulk-inserts the end state. Supply is deliberately uneven, as it
is in real food banks: pasta and beans pour in, while UHT milk, toiletries and coffee
rarely arrive, so the shelf view has genuine shortages to show.
"""

from __future__ import annotations

import random
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from pymongo.database import Database

from .catalogue import ITEMS, ITEMS_BY_SKU, Category, Diet
from .inventory import SnapshotStock, iso, usable_until, week_start
from .parcels import fill_parcel, summarise

DAYS = 84
OPEN_WEEKDAYS = {0, 2, 4, 5}  # Mon, Wed, Fri, Sat
VOUCHER_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
AGENCIES = (
    "Citizens Advice Wendlecombe",
    "St Aldhelm's Primary School",
    "Wendlecombe Health Centre",
    "Council Housing Options",
    "Jobcentre Plus",
    "Wendle Valley Young Carers",
)

# Relative supply per category, compared with what parcels use.
SUPPLY_FACTOR: dict[Category, float] = {
    Category.TINNED_PROTEIN: 1.04,
    Category.TINNED_VEG: 1.3,
    Category.TINNED_FRUIT: 1.15,
    Category.PASTA_RICE: 2.3,
    Category.CEREAL: 0.97,
    Category.SOUP: 1.05,
    Category.SAUCES: 1.4,
    Category.TEA_COFFEE: 0.7,
    Category.UHT_MILK: 0.55,
    Category.TOILETRIES: 0.45,
}
# Typical best-before horizon (days) when donated, by category.
SHELF_LIFE: dict[Category, tuple[int, int]] = {
    Category.TINNED_PROTEIN: (300, 900),
    Category.TINNED_VEG: (300, 900),
    Category.TINNED_FRUIT: (250, 700),
    Category.PASTA_RICE: (200, 600),
    Category.CEREAL: (60, 250),
    Category.SOUP: (200, 600),
    Category.SAUCES: (90, 300),
    Category.TEA_COFFEE: (300, 700),
    Category.UHT_MILK: (25, 120),
    Category.TOILETRIES: (700, 1100),
}
# Items per parcel by category for an average household (2 adults, 1 child, roughly).
AVERAGE_USE = {
    Category.TINNED_PROTEIN: 2.7,
    Category.TINNED_VEG: 4.7,
    Category.TINNED_FRUIT: 1.8,
    Category.PASTA_RICE: 1.6,
    Category.CEREAL: 1.2,
    Category.SOUP: 2.7,
    Category.SAUCES: 1.5,
    Category.TEA_COFFEE: 1.0,
    Category.UHT_MILK: 1.6,
    Category.TOILETRIES: 1.2,
}


def voucher_code(rng: random.Random) -> str:
    part = lambda: "".join(rng.choice(VOUCHER_ALPHABET) for _ in range(4))  # noqa: E731
    return f"WFB-{part()}-{part()}"


class _Ids:
    def __init__(self) -> None:
        self.counts: dict[str, int] = defaultdict(int)

    def next(self, name: str, prefix: str, width: int) -> str:
        self.counts[name] += 1
        return f"{prefix}{self.counts[name]:0{width}d}"


class Simulation:
    def __init__(self, seed: int, today: date) -> None:
        self.rng = random.Random(seed)
        self.today = today
        self.start = today - timedelta(days=DAYS)
        self.ids = _Ids()
        self.batches: list[dict[str, Any]] = []
        self.donations: list[dict[str, Any]] = []
        self.vouchers: list[dict[str, Any]] = []
        self.parcels: list[dict[str, Any]] = []
        self.writeoffs: list[dict[str, Any]] = []
        self.codes: set[str] = set()
        self.stock = SnapshotStock([], self.start)
        self.households = [self._household(i) for i in range(1, 421)]
        weights = [AVERAGE_USE[c] * SUPPLY_FACTOR[c] for c in Category]
        total = sum(weights)
        self.category_weights = [w / total for w in weights]

    def _household(self, n: int) -> dict[str, Any]:
        rng = self.rng
        adults = 1 if rng.random() < 0.55 else 2
        children = rng.choices([0, 1, 2, 3, 4], [0.45, 0.2, 0.2, 0.1, 0.05])[0]
        diets = [
            d
            for d, p in (
                (Diet.NO_PORK, 0.12),
                (Diet.VEGETARIAN, 0.08),
                (Diet.GLUTEN_FREE, 0.04),
                (Diet.NO_COOKER, 0.1),
            )
            if rng.random() < p
        ]
        return {
            "ref": f"H{n:04d}",
            "adults": adults,
            "children": children,
            "diets": [d.value for d in diets],
            "need": rng.random() ** 2,
        }

    # ---- supply ---------------------------------------------------------------------------

    def _line(self, day: date, category: Category | None = None) -> tuple[str, int, date]:
        rng = self.rng
        if category is None:
            category = rng.choices(list(Category), self.category_weights)[0]
        item = rng.choice([i for i in ITEMS if i.category is category])
        lo, hi = SHELF_LIFE[category]
        if rng.random() < 0.08:  # short-dated surplus, sometimes already past best-before
            best_before = day + timedelta(days=rng.randint(-40, 30))
        else:
            best_before = day + timedelta(days=rng.randint(lo, hi))
        return item.sku, 1, best_before

    def donate(
        self,
        day: date,
        source: str,
        donor: str,
        items: int,
        single: Category | None = None,
        short_dated: bool = False,
    ) -> None:
        """Items arrive as a few lines of several identical products, the way volunteers
        sort and weigh them in (one batch per product and best-before date)."""
        merged: dict[tuple[str, date], int] = defaultdict(int)
        remaining = items
        while remaining > 0:
            sku, _, bb = self._line(day, single)
            if short_dated:
                bb = day + timedelta(days=self.rng.randint(-27, -12))
            qty = min(
                remaining, self.rng.randint(1, 4) if source == "public" else self.rng.randint(2, 12)
            )
            merged[(sku, bb)] += qty
            remaining -= qty
        donation_id = self.ids.next("donation", "D", 5)
        grams = 0
        count = 0
        rejected = []
        for (sku, bb), qty in sorted(merged.items()):
            item = ITEMS_BY_SKU[sku]
            limit = usable_until(sku, bb)
            if limit < day:
                rejected.append(f"{qty} x {item.name}: past the best-before limit")
                continue
            batch = {
                "_id": self.ids.next("batch", "B", 6),
                "sku": sku,
                "category": item.category.value,
                "quantity": qty,
                "initial_quantity": qty,
                "best_before": iso(bb),
                "usable_until": iso(limit),
                "received_on": iso(day),
                "grams": item.grams,
                "donation_id": donation_id,
            }
            self.batches.append(batch)
            self.stock.add(batch)
            grams += qty * item.grams
            count += qty
        self.donations.append(
            {
                "_id": donation_id,
                "source": source,
                "donor": donor,
                "received_on": iso(day),
                "week": week_start(day),
                "items": count,
                "grams": grams,
                "rejected": rejected,
                "state": "received",
            }
        )

    def supply(self, day: date) -> None:
        rng = self.rng
        harvest = date(day.year, 9, 20) <= day <= date(day.year, 10, 20)
        winter_appeal = day >= date(day.year, 11, 20)
        for store in ("Tesmart Wendle Road", "Co-op Market Square"):
            self.donate(day, "supermarket", f"{store} collection point", rng.randint(55, 95))
        for _ in range(rng.randint(1, 4)):
            self.donate(day, "public", "Drop-in donation", rng.randint(3, 12))
        if day.weekday() == 6:  # Sunday: churches and schools
            factor = 3 if harvest else 1
            self.donate(day, "church", "St Aldhelm's Church", rng.randint(60, 140) * factor)
            if rng.random() < 0.5 or harvest:
                self.donate(day, "school", "Wendle Valley Academy", rng.randint(50, 120) * factor)
        if day.weekday() == 1:  # a deli's short-dated surplus: generous, but some will expire
            category = rng.choice([Category.SAUCES, Category.CEREAL, Category.SOUP])
            self.donate(
                day,
                "business",
                "Wendle Deli surplus",
                rng.randint(200, 320),
                single=category,
                short_dated=True,
            )
        if day.weekday() == 3 and (rng.random() < 0.6 or winter_appeal):
            category = rng.choice(
                [
                    Category.PASTA_RICE,
                    Category.TINNED_VEG,
                    Category.SOUP,
                    Category.TOILETRIES if winter_appeal else Category.SAUCES,
                ]
            )
            self.donate(
                day,
                "business",
                "Wendle Logistics staff appeal",
                rng.randint(80, 160),
                single=category,
            )

    # ---- demand ---------------------------------------------------------------------------

    def issue(self, household: dict[str, Any], day: date, status: str = "issued") -> dict:
        code = voucher_code(self.rng)
        while code in self.codes:
            code = voucher_code(self.rng)
        self.codes.add(code)
        voucher = {
            "_id": code,
            "agency": self.rng.choice(AGENCIES),
            "household_ref": household["ref"],
            "issued_on": iso(day),
            "expires_on": iso(day + timedelta(days=14)),
            "status": status,
            "adults": household["adults"],
            "children": household["children"],
            "diets": household["diets"],
        }
        self.vouchers.append(voucher)
        return voucher

    def parcels_for(self, day: date) -> None:
        rng = self.rng
        winter = 1.0 + 0.35 * max(0.0, (day - self.start).days - 50) / 34
        count = int(rng.gauss(17, 3) * winter)
        weights = [0.2 + h["need"] for h in self.households]
        for household in rng.choices(self.households, weights, k=max(count, 5)):
            voucher = self.issue(household, day - timedelta(days=rng.randint(0, 6)))
            diets = frozenset(Diet(d) for d in household["diets"])
            lines = fill_parcel(self.stock, household["adults"], household["children"], diets)
            plan = summarise(
                voucher["_id"], household["adults"], household["children"], diets, lines
            )
            voucher["status"] = "redeemed"
            voucher["redeemed_on"] = iso(day)
            status = "collected" if rng.random() > 0.03 else "packed"
            self.parcels.append(
                {
                    "_id": self.ids.next("parcel", "P", 5),
                    **plan.model_dump(mode="json"),
                    "household_ref": household["ref"],
                    "people": household["adults"] + household["children"],
                    "status": status,
                    "packed_on": iso(day),
                    "week": week_start(day),
                    "reviewed_by_coordinator": False,
                    **({"collected_on": iso(day)} if status == "collected" else {}),
                }
            )

    def write_off(self, day: date) -> None:
        for batch in self.stock.expire(day):
            self.writeoffs.append(
                {
                    "batch_id": batch["_id"],
                    "sku": batch["sku"],
                    "category": batch["category"],
                    "quantity": batch["quantity"],
                    "grams": batch["quantity"] * batch["grams"],
                    "written_off_on": iso(day),
                    "week": week_start(day),
                    "reason": "past usable-until date",
                }
            )
            batch["quantity"] = 0

    def opening_stock(self) -> None:
        """A stocktake on day one: roughly three weeks of supply already on the shelves."""
        self.donate(self.start, "business", "Opening stocktake", 1100)

    def run(self) -> None:
        self.opening_stock()
        for offset in range(DAYS):
            day = self.start + timedelta(days=offset)
            self.stock.today = day
            self.supply(day)
            if day.weekday() in OPEN_WEEKDAYS:
                self.parcels_for(day)
            if day.weekday() == 0:
                self.write_off(day)
        self.stock.today = self.today
        self.supply(self.today)
        # Today's referrals, waiting to be packed (some households at their allowance).
        frequent = sorted(self.households, key=lambda h: -h["need"])[:3]
        for household in frequent:
            already = sum(
                1
                for v in self.vouchers
                if v["household_ref"] == household["ref"] and v["status"] == "redeemed"
            )
            while already < 3:
                v = self.issue(
                    household, self.today - timedelta(days=40 + already * 20), status="redeemed"
                )
                v["redeemed_on"] = v["issued_on"]
                already += 1
            self.issue(household, self.today)
        window = iso(self.today - timedelta(days=182))
        used: dict[str, int] = defaultdict(int)
        for v in self.vouchers:
            if v["status"] == "redeemed" and v["redeemed_on"] >= window:
                used[v["household_ref"]] += 1
        within_allowance = [h for h in self.households if used[h["ref"]] < 3]
        for household in self.rng.sample(within_allowance, 14):
            self.issue(household, self.today - timedelta(days=self.rng.randint(0, 3)))
        expired = self.rng.choice(self.households)
        self.issue(expired, self.today - timedelta(days=20))  # expired, never used


def seed_database(db: Database, seed: int, today: date) -> dict[str, int]:
    sim = Simulation(seed, today)
    sim.run()
    for name in ("batches", "donations", "vouchers", "parcels", "writeoffs"):
        db[name].delete_many({})
        rows = getattr(sim, name)
        if rows:
            db[name].insert_many(rows)
    for name, value in sim.ids.counts.items():
        db.counters.update_one({"_id": name}, {"$set": {"value": value}}, upsert=True)
    return {
        name: len(getattr(sim, name))
        for name in ("batches", "donations", "vouchers", "parcels", "writeoffs")
    }

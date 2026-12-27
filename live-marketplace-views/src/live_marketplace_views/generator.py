"""An invented year at the marketplace, as the untidy stream of events a real one would send."""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from live_marketplace_views.marketplace import CATEGORIES, REGIONS

FIRST_DAY = date(2026, 1, 1)
DAYS = 360
_FIRST = ("Amber", "Birch", "Copper", "Driftwood", "Elm", "Fern", "Harbour", "Indigo", "Juniper")
_SECOND = ("Bench", "Forge", "Kiln", "Loft", "Needle", "Press", "Studio", "Thread", "Workshop")
_THINGS = {
    "ceramics": ("mug", "bowl", "vase"),
    "jewellery": ("ring", "brooch", "pendant"),
    "knitwear": ("scarf", "jumper", "mittens"),
    "lighting": ("lamp", "lantern", "shade"),
    "prints": ("linocut", "poster", "map"),
    "toys": ("puzzle", "puppet", "train"),
    "woodwork": ("spoon", "stool", "box"),
}


@dataclass(frozen=True)
class Scale:
    lines: int = 20_000

    @property
    def sellers(self) -> int:
        return max(20, self.lines // 150)

    @property
    def listings(self) -> int:
        return self.sellers * 8


class EventStream:
    """The same seed always gives the same events, in the same order."""

    def __init__(self, scale: Scale, seed: int = 7) -> None:
        self.scale = scale
        self._random = random.Random(seed)
        self._number = 0
        self._versions: dict[tuple[str, int], int] = {}

    def event(self, table: str, row: dict[str, Any], op: str = "upsert") -> dict[str, Any]:
        """The next version of a row, as a new event."""
        self._number += 1
        key = (table, next(iter(row.values())))
        self._versions[key] = self._versions.get(key, 0) + 1
        return {
            "event_id": f"e{self._number:08d}",
            "table": table,
            "op": op,
            "version": self._versions[key],
            "row": row,
        }

    def catalogue(self) -> Iterator[dict[str, Any]]:
        rnd = self._random
        for seller_id in range(1, self.scale.sellers + 1):
            yield self.event("sellers", self.seller(seller_id))
        for listing_id in range(1, self.scale.listings + 1):
            yield self.event("listings", self.listing(listing_id, rnd.choice(CATEGORIES)))

    def seller(self, seller_id: int, commission_bp: int = 1200) -> dict[str, Any]:
        name = f"{_FIRST[seller_id % 9]} {_SECOND[seller_id // 9 % 9]} {seller_id}"
        region = REGIONS[seller_id * 7 % len(REGIONS)]
        return {
            "seller_id": seller_id,
            "seller_name": name,
            "region": region,
            "commission_bp": commission_bp,
        }

    def listing(self, listing_id: int, category: str) -> dict[str, Any]:
        thing = _THINGS[category][listing_id % 3]
        return {
            "listing_id": listing_id,
            "seller_id": 1 + (listing_id - 1) // 8,
            "title": f"{_FIRST[listing_id % 9]} {thing} no. {listing_id}",
            "category": category,
        }

    def trade(self) -> Iterator[dict[str, Any]]:
        """Orders, and what happens to them. Some events overtake others on the way."""
        waiting: list[tuple[int, int, dict[str, Any]]] = []
        for line_id in range(1, self.scale.lines + 1):
            for delay, event in self._order(line_id):
                waiting.append((line_id + delay, len(waiting), event))
        waiting.sort(key=lambda entry: entry[:2])
        for _, _, event in waiting:
            yield event
            if self._random.random() < 0.01:
                yield event  # sent twice

    def _order(self, line_id: int) -> Iterator[tuple[int, dict[str, Any]]]:
        rnd = self._random
        # A few listings sell far more than the rest, and the newest sellers have none yet.
        listing_id = 1 + int(self.scale.listings * 0.97 * rnd.random() ** 2.5)
        row = {
            "line_id": line_id,
            "listing_id": listing_id,
            "buyer_id": 1 + int(self.scale.lines / 4 * rnd.random() ** 1.5),
            "ordered_on": (
                FIRST_DAY + timedelta(days=DAYS * (line_id - 1) // self.scale.lines)
            ).isoformat(),
            "quantity": rnd.choice((1, 1, 1, 1, 2, 2, 3)),
            "unit_pence": 100 * rnd.randint(4, 120) - rnd.choice((0, 1, 5)),
            "status": "placed",
        }
        placed = self.event("order_lines", row)
        fate = rnd.random()
        if fate < 0.002:
            broken = {**placed, "row": {**row, "unit_pence": "12.50"}}
            yield 0, broken
            return
        yield rnd.choice((0, 0, 0, 0, 25)), placed
        yield (
            rnd.randint(5, 400),
            self.event("order_lines", {**row, "status": "cancelled" if fate < 0.04 else "shipped"}),
        )
        # Every ninth seller has a quality problem.
        faulty = (1 + (listing_id - 1) // 8) % 9 == 0
        if fate > 0.04 and rnd.random() < (0.16 if faulty else 0.04):
            gross = row["quantity"] * row["unit_pence"]
            amount = gross if rnd.random() < 0.7 else max(1, gross // 4)
            refund = {"refund_id": line_id, "line_id": line_id, "refund_pence": amount}
            yield rnd.choice((0, 300, 2000, 9000)), self.event("refunds", refund)

    def corrections(self, number: int) -> Iterator[dict[str, Any]]:
        """Listings put in another category: small events that move a whole history of sales."""
        for _ in range(number):
            listing_id = self._random.randint(1, self.scale.listings)
            yield self.event("listings", self.listing(listing_id, self._random.choice(CATEGORIES)))

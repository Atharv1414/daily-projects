"""Referral vouchers and emergency parcels.

Packing a parcel touches three collections without a multi-document transaction (the demo
and CI run a standalone MongoDB, where transactions are unavailable). Instead each step is
a single-document conditional update, done in an order that can be undone:

1. claim the voucher       issued -> redeemed   (fails if someone else redeemed it)
2. allocate stock          quantity >= n        (per batch; never oversells)
3. insert the parcel       unique on voucher    (one parcel per voucher)

If step 2 or 3 fails, the stock taken so far is put back and the voucher is returned to
'issued' (a compensating action), then the error is raised.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from pymongo import ReturnDocument
from pymongo.database import Database

from .catalogue import (
    CATEGORIES,
    ITEMS,
    ITEMS_BY_SKU,
    SUBSTITUTES,
    Category,
    Diet,
    parcel_template,
    suitable,
)
from .errors import Conflict, Forbidden, InvalidState, NeedsReview, NotFound
from .inventory import LiveStock, StockView, iso, next_id, week_start
from .models import Allocation, Parcel, ParcelPlan, ParcelRequest, PlannedLine, Voucher

log = logging.getLogger(__name__)


def eligible_skus(category: Category, diets: frozenset[Diet]) -> frozenset[str]:
    return frozenset(i.sku for i in ITEMS if i.category is category and suitable(i, diets))


def fill_parcel(
    stock: StockView, adults: int, children: int, diets: frozenset[Diet]
) -> list[PlannedLine]:
    """Applies the parcel template, then substitutions, against any stock view."""
    lines: list[PlannedLine] = []
    for line in parcel_template(adults, children):
        taken = stock.take(line.category, eligible_skus(line.category, diets), line.quantity)
        packed = sum(a.quantity for a in taken)
        lines.append(
            PlannedLine(
                category=line.category,
                label=CATEGORIES[line.category].label,
                wanted=line.quantity,
                packed=packed,
                allocations=taken,
            )
        )
        missing = line.quantity - packed
        for substitute in SUBSTITUTES.get(line.category, ()):
            if missing == 0:
                break
            extra = stock.take(substitute, eligible_skus(substitute, diets), missing)
            got = sum(a.quantity for a in extra)
            if got:
                lines.append(
                    PlannedLine(
                        category=substitute,
                        label=CATEGORIES[substitute].label,
                        wanted=missing,
                        packed=got,
                        substituted_from=line.category,
                        allocations=extra,
                    )
                )
                missing -= got
    return lines


def summarise(
    voucher: str, adults: int, children: int, diets: frozenset[Diet], lines: list[PlannedLine]
) -> ParcelPlan:
    wanted = sum(line.wanted for line in lines if line.substituted_from is None)
    packed = sum(line.packed for line in lines)
    covered: dict[Category, int] = {}
    for line in lines:
        origin = line.substituted_from or line.category
        covered[origin] = covered.get(origin, 0) + line.packed
    short = []
    for line in lines:
        if line.substituted_from is None and covered[line.category] < line.wanted:
            short.append(f"{line.label}: {line.wanted - covered[line.category]} short")
    grams = 0
    for line in lines:
        for a in line.allocations:
            grams += a.quantity * ITEMS_BY_SKU[a.sku].grams
    return ParcelPlan(
        voucher=voucher,
        adults=adults,
        children=children,
        diets=sorted(diets),
        lines=lines,
        items_wanted=wanted,
        items_packed=packed,
        short=short,
        kilograms=round(grams / 1000, 2),
    )


class ParcelService:
    def __init__(self, db: Database, redemptions_before_review: int, window_days: int) -> None:
        self.db = db
        self.limit = redemptions_before_review
        self.window_days = window_days

    # ---- vouchers -------------------------------------------------------------------------

    def _voucher_doc(self, code: str) -> dict[str, Any]:
        doc = self.db.vouchers.find_one({"_id": code})
        if doc is None:
            raise NotFound(f"voucher {code} was not found; check the code with the referrer")
        return doc

    def redemptions_in_window(self, household_ref: str, today: date) -> int:
        since = iso(today - timedelta(days=self.window_days))
        return self.db.vouchers.count_documents(
            {"household_ref": household_ref, "status": "redeemed", "redeemed_on": {"$gte": since}}
        )

    def voucher(self, code: str, today: date) -> Voucher:
        return self._to_voucher(self._voucher_doc(code), today)

    def _to_voucher(self, doc: dict[str, Any], today: date) -> Voucher:
        return Voucher(
            code=doc["_id"],
            agency=doc["agency"],
            issued_on=date.fromisoformat(doc["issued_on"]),
            expires_on=date.fromisoformat(doc["expires_on"]),
            status=doc["status"],
            adults=doc["adults"],
            children=doc["children"],
            diets=[Diet(d) for d in doc["diets"]],
            redemptions_in_window=self.redemptions_in_window(doc["household_ref"], today),
        )

    def awaiting_collection(self, today: date) -> list[Voucher]:
        """Vouchers that are valid today and not yet used, newest first."""
        docs = self.db.vouchers.find(
            {
                "status": "issued",
                "issued_on": {"$lte": iso(today)},
                "expires_on": {"$gte": iso(today)},
            }
        ).sort([("issued_on", -1), ("_id", 1)])
        return [self._to_voucher(d, today) for d in docs]

    def _household(
        self, request: ParcelRequest, doc: dict[str, Any]
    ) -> tuple[int, int, frozenset[Diet]]:
        adults = request.adults if request.adults is not None else doc["adults"]
        children = request.children if request.children is not None else doc["children"]
        diets = request.diets if request.diets is not None else [Diet(d) for d in doc["diets"]]
        return adults, children, frozenset(diets)

    def _check(self, request: ParcelRequest, doc: dict[str, Any], role: str, today: date) -> bool:
        """Validates a voucher for use today. Returns True if a coordinator override applied."""
        if doc["status"] == "redeemed":
            raise Conflict(f"voucher {doc['_id']} was already used on {doc.get('redeemed_on')}")
        if doc["status"] == "void":
            raise InvalidState(f"voucher {doc['_id']} was cancelled by the referrer")
        if iso(today) > doc["expires_on"]:
            raise InvalidState(
                f"voucher {doc['_id']} expired on {doc['expires_on']}; ask the referrer to reissue"
            )
        used = self.redemptions_in_window(doc["household_ref"], today)
        if used < self.limit:
            return False
        if not request.override_review:
            raise NeedsReview(
                f"this household has had {used} parcels in the last {self.window_days} days; "
                "a coordinator should talk to them and the referrer about longer-term support",
                [{"redemptions_in_window": used, "limit": self.limit}],
            )
        if role != "coordinator":
            raise Forbidden("only a coordinator can approve a parcel beyond the allowance")
        return True

    # ---- parcels --------------------------------------------------------------------------

    def plan(self, request: ParcelRequest, stock: StockView, role: str, today: date) -> ParcelPlan:
        doc = self._voucher_doc(request.voucher)
        self._check(request, doc, role, today)
        adults, children, diets = self._household(request, doc)
        return summarise(
            doc["_id"], adults, children, diets, fill_parcel(stock, adults, children, diets)
        )

    def pack(self, request: ParcelRequest, role: str, today: date) -> Parcel:
        doc = self._voucher_doc(request.voucher)
        reviewed = self._check(request, doc, role, today)
        adults, children, diets = self._household(request, doc)
        claimed = self.db.vouchers.find_one_and_update(
            {"_id": doc["_id"], "status": "issued"},
            {"$set": {"status": "redeemed", "redeemed_on": iso(today)}},
            return_document=ReturnDocument.AFTER,
        )
        if claimed is None:
            raise Conflict(f"voucher {doc['_id']} was used by another packer a moment ago")
        stock = LiveStock(self.db, today)
        lines: list[PlannedLine] = []
        try:
            lines = fill_parcel(stock, adults, children, diets)
            plan = summarise(doc["_id"], adults, children, diets, lines)
            parcel_id = next_id(self.db, "parcel", "P", 5)
            self.db.parcels.insert_one(
                {
                    "_id": parcel_id,
                    **plan.model_dump(mode="json"),
                    "household_ref": doc["household_ref"],
                    "people": adults + children,
                    "status": "packed",
                    "packed_on": iso(today),
                    "week": week_start(today),
                    "reviewed_by_coordinator": reviewed,
                }
            )
        except Exception:
            stock.release(a for line in lines for a in line.allocations)
            self.db.vouchers.update_one(
                {"_id": doc["_id"], "status": "redeemed"},
                {"$set": {"status": "issued"}, "$unset": {"redeemed_on": ""}},
            )
            log.exception("parcel packing rolled back", extra={"voucher": doc["_id"]})
            raise
        log.info("parcel packed", extra={"parcel": parcel_id, "items": plan.items_packed})
        return self.get(parcel_id)

    def get(self, parcel_id: str) -> Parcel:
        doc = self.db.parcels.find_one({"_id": parcel_id})
        if doc is None:
            raise NotFound(f"parcel {parcel_id} was not found")
        return Parcel(id=doc["_id"], **{k: v for k, v in doc.items() if k in Parcel.model_fields})

    def _transition(self, parcel_id: str, source: str, target: str, today: date) -> dict:
        doc = self.db.parcels.find_one_and_update(
            {"_id": parcel_id, "status": source},
            {"$set": {"status": target, f"{target}_on": iso(today)}},
            return_document=ReturnDocument.BEFORE,
        )
        if doc is None:
            current = self.db.parcels.find_one({"_id": parcel_id})
            if current is None:
                raise NotFound(f"parcel {parcel_id} was not found")
            raise InvalidState(f"parcel {parcel_id} is {current['status']}, not {source}")
        return doc

    def collect(self, parcel_id: str, today: date) -> Parcel:
        self._transition(parcel_id, "packed", "collected", today)
        return self.get(parcel_id)

    def cancel(self, parcel_id: str, today: date) -> Parcel:
        """The household did not come: food goes back on the shelf, the voucher can be reused."""
        doc = self._transition(parcel_id, "packed", "cancelled", today)
        allocations = [Allocation(**a) for line in doc["lines"] for a in line["allocations"]]
        LiveStock(self.db, today).release(allocations)
        self.db.vouchers.update_one(
            {"_id": doc["voucher"], "status": "redeemed"},
            {"$set": {"status": "issued"}, "$unset": {"redeemed_on": ""}},
        )
        return self.get(parcel_id)

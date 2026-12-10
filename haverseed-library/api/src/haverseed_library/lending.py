"""Borrowing and returning. MongoDB runs here as a single server, where multi-document
transactions are not available, so every step is one atomic update that is safe on its own:

  1. reserve the member's allowance   (conditional $inc on one counter document)
  2. take each packet                 (conditional $inc on one batch document)
  3. insert the loan                  (unique on member + idempotency key)

If a later step fails, the earlier ones are undone. A crash between steps can leave a packet
reserved that nobody has; it can never lend a packet that does not exist.
"""

from __future__ import annotations

import logging
import secrets
from datetime import date

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from .catalogue import batch_germination
from .errors import AllowanceUsed, Conflict, NotFound, OutOfStock
from .models import GerminationIn, LoanIn, ReturnIn
from .science import crossing_risk

log = logging.getLogger(__name__)


def season_of(day: date) -> int:
    """Seed is lent from October for the following spring, so the season starts in autumn."""
    return day.year + 1 if day.month >= 10 else day.year


class Lending:
    def __init__(self, db: Database, today: date, packets_per_season: int) -> None:
        self.db = db
        self.today = today
        self.limit = packets_per_season

    # ---- borrowing -------------------------------------------------------------------------

    def borrow(self, member: dict, request: LoanIn, key: str | None) -> tuple[dict, bool]:
        """Returns the loan and whether it was created now (False: a repeat of the same request)."""
        if key and (earlier := self._replay(member, request, key)):
            return earlier, False
        varieties = {
            v["_id"]: v for v in self.db.varieties.find({"_id": {"$in": request.varieties}})
        }
        missing = [slug for slug in request.varieties if slug not in varieties]
        if missing:
            raise NotFound("Some of these are not in the catalogue.", missing)

        season = season_of(self.today)
        self._reserve_allowance(member["_id"], season, len(request.varieties))
        lines: list[dict] = []
        try:
            for slug in request.varieties:
                batch = self._take_packet(varieties[slug])
                if batch is None:
                    raise OutOfStock(
                        f"The last packet of {varieties[slug]['name']} has just gone. "
                        "Nothing was borrowed.",
                        [slug],
                    )
                lines.append({"variety": slug, "name": varieties[slug]["name"], "batch": batch})
            loan = {
                "_id": f"L{season}-{secrets.token_hex(4).upper()}",
                "member": member["_id"],
                "season": season,
                "lent_on": self.today.isoformat(),
                "lines": lines,
            }
            if key:
                loan["idempotency_key"] = key
            self.db.loans.insert_one(loan)
        except Exception as error:
            self._undo(member["_id"], season, len(request.varieties), lines)
            # Two identical requests raced: the other one won, so return its loan.
            if isinstance(error, DuplicateKeyError) and key:
                earlier = self._replay(member, request, key)
                if earlier:
                    return earlier, False
            raise
        log.info("lent", extra={"loan": loan["_id"], "packets": len(lines)})
        return loan_view(loan, set()), True

    def _replay(self, member: dict, request: LoanIn, key: str) -> dict | None:
        loan = self.db.loans.find_one({"member": member["_id"], "idempotency_key": key})
        if loan is None:
            return None
        if [line["variety"] for line in loan["lines"]] != request.varieties:
            raise Conflict("That request key was already used for a different loan.")
        return loan_view(loan, self._returned([loan["_id"]]))

    def _reserve_allowance(self, member_id: str, season: int, packets: int) -> None:
        counter = f"{member_id}:{season}"
        self.db.allowances.update_one({"_id": counter}, {"$setOnInsert": {"used": 0}}, upsert=True)
        # The filter and the increment are one atomic step, so two open tabs cannot both fit in.
        reserved = self.db.allowances.find_one_and_update(
            {"_id": counter, "used": {"$lte": self.limit - packets}}, {"$inc": {"used": packets}}
        )
        if reserved is None:
            left = self.allowance(member_id)["left"]
            raise AllowanceUsed(
                f"You can borrow {self.limit} packets a season and have {left} left. "
                f"This would take {packets}."
            )

    def _take_packet(self, variety: dict) -> str | None:
        """Lends the batch most likely to grow. Retries when someone else takes the last one."""
        query = {"variety": variety["_id"], "status": "shelf", "packets": {"$gt": 0}}
        candidates = list(self.db.batches.find(query))
        candidates.sort(
            key=lambda b: (
                -batch_germination(b, variety["half_life"], self.today)["now"],
                b["_id"],
            )
        )
        for batch in candidates:
            taken = self.db.batches.find_one_and_update(
                {"_id": batch["_id"], "status": "shelf", "packets": {"$gt": 0}},
                {"$inc": {"packets": -1}},
            )
            if taken is not None:
                return taken["_id"]
        return None

    def _undo(self, member_id: str, season: int, packets: int, lines: list[dict]) -> None:
        for line in lines:
            self.db.batches.update_one({"_id": line["batch"]}, {"$inc": {"packets": 1}})
        self.db.allowances.update_one(
            {"_id": f"{member_id}:{season}"}, {"$inc": {"used": -packets}}
        )

    # ---- the member's own page -------------------------------------------------------------

    def allowance(self, member_id: str) -> dict:
        season = season_of(self.today)
        counter = self.db.allowances.find_one({"_id": f"{member_id}:{season}"}) or {"used": 0}
        used = counter["used"]
        return {"season": season, "limit": self.limit, "used": used, "left": self.limit - used}

    def loans(self, member_id: str) -> list[dict]:
        found = list(
            self.db.loans.find({"member": member_id}).sort([("lent_on", -1), ("_id", 1)]).limit(50)
        )
        returned = self._returned([loan["_id"] for loan in found])
        return [loan_view(loan, returned) for loan in found]

    def _returned(self, loan_ids: list[str]) -> set[tuple[str, str]]:
        batches = self.db.batches.find({"loan": {"$in": loan_ids}}, {"loan": 1, "variety": 1})
        return {(b["loan"], b["variety"]) for b in batches}

    # ---- returning -------------------------------------------------------------------------

    def bring_back(self, member: dict, loan_id: str, request: ReturnIn) -> dict:
        loan = self.db.loans.find_one({"_id": loan_id, "member": member["_id"]})
        if loan is None:
            raise NotFound("We cannot find that loan on your card.")
        line = next((x for x in loan["lines"] if x["variety"] == request.variety), None)
        if line is None:
            raise NotFound("That variety was not part of this loan.")
        variety = self.db.varieties.find_one({"_id": request.variety})
        parent = self.db.batches.find_one({"_id": line["batch"]})
        verdict = crossing_risk(
            pollination=variety["pollination"],
            isolation_m=variety["isolation_m"],
            min_plants=variety["min_plants"],
            plants=request.plants,
            nearest_m=request.nearest_m,
            protected=request.protected,
        )
        batch = {
            "_id": f"B{self.today.year}-{secrets.token_hex(4).upper()}",
            "variety": request.variety,
            "parent": parent["_id"],
            "generation": parent["generation"] + 1,
            "harvested": min(self.today, date(loan["season"], 10, 1)).isoformat(),
            "garden": member["garden"],
            "packets": request.packets,
            # Everything waits for a germination test; nothing untested is lent.
            "status": "quarantine" if verdict.level != "crossed" else "rejected",
            "verdict": verdict.level,
            "reasons": list(verdict.reasons),
            "tests": [],
            "note": request.note.strip(),
            "loan": loan_id,
            "season": loan["season"],
        }
        try:
            self.db.batches.insert_one(batch)
        except DuplicateKeyError as error:
            raise Conflict("You have already returned seed from this packet.") from error
        log.info("returned", extra={"batch": batch["_id"], "verdict": verdict.level})
        return {
            "id": batch["_id"],
            "variety": request.variety,
            "name": variety["name"],
            "generation": batch["generation"],
            "packets": request.packets,
            "verdict": verdict.level,
            "reasons": batch["reasons"],
        }

    # ---- the librarian's desk --------------------------------------------------------------

    def waiting(self) -> list[dict]:
        names = {v["_id"]: v["name"] for v in self.db.varieties.find({}, {"name": 1})}
        found = self.db.batches.find({"status": "quarantine"}).sort([("harvested", 1), ("_id", 1)])
        return [
            {
                "id": b["_id"],
                "variety": b["variety"],
                "name": names[b["variety"]],
                "garden": b["garden"],
                "harvested": b["harvested"],
                "packets": b["packets"],
                "verdict": b.get("verdict", "true"),
                "reasons": b.get("reasons", []),
                "tests": b["tests"],
            }
            for b in found
        ]

    def record_test(self, batch_id: str, request: GerminationIn) -> dict:
        test = {
            "on": self.today.isoformat(),
            "sown": request.sown,
            "sprouted": request.sprouted,
        }
        batch = self.db.batches.find_one_and_update(
            {"_id": batch_id, "status": {"$ne": "rejected"}},
            {"$push": {"tests": test}},
            return_document=ReturnDocument.AFTER,
        )
        if batch is None:
            raise NotFound(f"There is no batch {batch_id} waiting for a test.")
        return {"id": batch_id, "status": batch["status"], "tests": batch["tests"]}

    def review(self, batch_id: str, decision: str) -> dict:
        status = "shelf" if decision == "shelve" else "rejected"
        query: dict = {"_id": batch_id, "status": "quarantine"}
        if decision == "shelve":
            query["tests.0"] = {"$exists": True}
        done = self.db.batches.update_one(query, {"$set": {"status": status}})
        if done.modified_count == 1:
            return {"id": batch_id, "status": status}
        batch = self.db.batches.find_one({"_id": batch_id})
        if batch is None:
            raise NotFound(f"There is no batch {batch_id}.")
        if batch["status"] != "quarantine":
            raise Conflict(f"Batch {batch_id} has already been reviewed.")
        raise Conflict("Record a germination test before this seed goes on the shelf.")


def loan_view(loan: dict, returned: set[tuple[str, str]]) -> dict:
    return {
        "id": loan["_id"],
        "season": loan["season"],
        "lent_on": loan["lent_on"],
        "lines": [
            {**line, "returned": (loan["_id"], line["variety"]) in returned}
            for line in loan["lines"]
        ],
    }

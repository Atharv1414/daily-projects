"""Reading the catalogue: what is on the shelf, how well it will grow, and what is at risk."""

from __future__ import annotations

from datetime import date

from pymongo.database import Database

from .errors import NotFound
from .lineage import family_tree, living_lines
from .science import germination_now, wilson_interval

KEEPER_YEARS = 3
ENOUGH_KEEPERS = 3
ENOUGH_PACKETS = 12
POOR_GERMINATION = 0.5


def years_between(earlier: str, later: date) -> float:
    return max(0.0, (later - date.fromisoformat(earlier)).days / 365.25)


def batch_germination(batch: dict, half_life: float, today: date) -> dict:
    """Latest test result carried forward to today."""
    if not batch["tests"]:
        return {"now": 0.0, "low": 0.0, "high": 1.0, "tested_on": None, "sown": 0, "sprouted": 0}
    test = batch["tests"][-1]
    rate = test["sprouted"] / test["sown"]
    age = years_between(test["on"], today)
    low, high = wilson_interval(test["sprouted"], test["sown"])
    return {
        "now": round(germination_now(rate, age, half_life), 3),
        "low": round(germination_now(low, age, half_life), 3),
        "high": round(germination_now(high, age, half_life), 3),
        "tested_on": test["on"],
        "sown": test["sown"],
        "sprouted": test["sprouted"],
    }


class Catalogue:
    def __init__(self, db: Database, today: date) -> None:
        self.db = db
        self.today = today

    def _shelf(self) -> dict[str, list[dict]]:
        shelf: dict[str, list[dict]] = {}
        query = {"status": "shelf", "packets": {"$gt": 0}}
        for batch in self.db.batches.find(query).sort([("harvested", -1), ("_id", 1)]):
            shelf.setdefault(batch["variety"], []).append(batch)
        return shelf

    def _keepers(self) -> dict[str, int]:
        """Gardens that brought seed back in the last three years, per variety."""
        since = self.today.replace(year=self.today.year - KEEPER_YEARS, day=1).isoformat()
        pipeline = [
            {"$match": {"harvested": {"$gte": since}, "status": {"$ne": "rejected"}}},
            {"$group": {"_id": {"variety": "$variety", "garden": "$garden"}}},
            {"$group": {"_id": "$_id.variety", "gardens": {"$sum": 1}}},
        ]
        return {row["_id"]: row["gardens"] for row in self.db.batches.aggregate(pipeline)}

    def _summary(self, variety: dict, batches: list[dict], keepers: int) -> dict:
        growth = [batch_germination(b, variety["half_life"], self.today)["now"] for b in batches]
        packets = sum(b["packets"] for b in batches)
        best = max(growth, default=0.0)
        risks = []
        if keepers < ENOUGH_KEEPERS:
            gardens = "garden has" if keepers == 1 else "gardens have"
            count = f"Only {keepers}" if keepers else "No"
            risks.append(f"{count} {gardens} returned seed in three years")
        if packets < ENOUGH_PACKETS:
            risks.append(f"{packets or 'No'} {'packet' if packets == 1 else 'packets'} left")
        if batches and best < POOR_GERMINATION:
            risks.append("Our freshest seed is getting old")
        return {
            "slug": variety["_id"],
            "name": variety["name"],
            "crop": variety["crop"],
            "blurb": variety["blurb"],
            "level": variety["level"],
            "pollination": variety["pollination"],
            "sow": variety["sow"],
            "harvest": variety["harvest"],
            "look": variety["look"],
            "packets": packets,
            "keepers": keepers,
            "germination": best,
            # Two warnings, or an empty shelf, put a variety on the list that needs growers.
            "at_risk": len(risks) >= 2 or packets == 0,
            "risks": risks,
        }

    def list(self) -> list[dict]:
        shelf, keepers = self._shelf(), self._keepers()
        return [
            self._summary(v, shelf.get(v["_id"], []), keepers.get(v["_id"], 0))
            for v in self.db.varieties.find().sort([("crop", 1), ("name", 1)])
        ]

    def get(self, slug: str) -> dict:
        variety = self.db.varieties.find_one({"_id": slug})
        if variety is None:
            raise NotFound("We do not have that variety.")
        batches = self._shelf().get(slug, [])
        tree = family_tree(self.db, slug)
        alive = living_lines(tree["batches"])
        for node in tree["batches"]:
            node["living"] = node["id"] in alive
        return {
            **self._summary(variety, batches, self._keepers().get(slug, 0)),
            "latin": variety["latin"],
            "story": variety["story"],
            "isolation_m": variety["isolation_m"],
            "min_plants": variety["min_plants"],
            "saving": variety["saving"],
            "shelf": [
                {
                    "id": b["_id"],
                    "garden": b["garden"],
                    "harvested": b["harvested"],
                    "packets": b["packets"],
                    "generation": b["generation"],
                    "germination": batch_germination(b, variety["half_life"], self.today),
                }
                for b in batches
            ],
            "tree": tree,
        }

    def stats(self) -> dict:
        items = self.list()
        totals = list(
            self.db.batches.aggregate(
                [
                    {"$match": {"status": {"$ne": "rejected"}}},
                    {
                        "$group": {
                            "_id": None,
                            "batches": {"$sum": 1},
                            "generations": {"$max": "$generation"},
                        }
                    },
                ]
            )
        )
        seasons = self.db.loans.aggregate(
            [
                {"$unwind": "$lines"},
                {"$group": {"_id": "$season", "lent": {"$sum": 1}}},
                {"$sort": {"_id": 1}},
            ]
        )
        returned = {
            row["_id"]: row["returned"]
            for row in self.db.batches.aggregate(
                [
                    {"$match": {"loan": {"$exists": True}}},
                    {"$group": {"_id": "$season", "returned": {"$sum": 1}}},
                ]
            )
        }
        return {
            "today": self.today.isoformat(),
            "varieties": len(items),
            "packets": sum(i["packets"] for i in items),
            "at_risk": sum(i["at_risk"] for i in items),
            "gardens": len(self.db.batches.distinct("garden")),
            "batches": totals[0]["batches"] if totals else 0,
            "longest_line": totals[0]["generations"] if totals else 0,
            "seasons": [
                {"season": s["_id"], "lent": s["lent"], "returned": returned.get(s["_id"], 0)}
                for s in seasons
            ],
        }

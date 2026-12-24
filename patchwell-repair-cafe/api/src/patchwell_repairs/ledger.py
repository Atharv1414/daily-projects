"""The fix ledger: search, totals, and the odds for each part."""

from __future__ import annotations

import re

from pymongo import DESCENDING
from pymongo.database import Database

from .catalogue import BY_ID, ITEMS
from .odds import odds

PAGE = 12
STOP = frozenset(
    (
        *("a", "an", "and", "at", "but", "by", "for", "from", "had", "has", "in", "into", "is"),
        *("it", "its", "of", "off", "on", "one", "or", "so", "than", "that", "the", "then"),
        *("this", "to", "up", "was", "were", "with"),
    )
)


def words(text: str) -> list[str]:
    """The distinct words of a note, for the search index."""
    found = re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))
    return sorted({w for w in found if w not in STOP and len(w) > 1})


class Ledger:
    def __init__(self, db: Database) -> None:
        self.db = db

    def search(
        self,
        item: str | None = None,
        part: str | None = None,
        outcome: str | None = None,
        text: str | None = None,
        page: int = 1,
    ) -> dict:
        query: dict = {k: v for k, v in (("item", item), ("part", part), ("outcome", outcome)) if v}
        terms = words(text or "")
        if text and text.strip() and not terms:
            terms = [""]  # only words like "the": matches everything that has a note
        if terms:
            # Anchored prefixes use the index on `words`, and match while someone is still typing.
            # `words()` leaves only letters and digits, so nothing here can be a pattern.
            query["$and"] = [{"words": {"$regex": f"^{term}"}} for term in terms]
        total = self.db.repairs.count_documents(query)
        rows = (
            self.db.repairs.find(query, {"words": 0})
            .sort([("date", DESCENDING), ("_id", DESCENDING)])
            .skip((page - 1) * PAGE)
            .limit(PAGE)
        )
        return {
            "total": total,
            "page": page,
            "pages": max(1, -(-total // PAGE)),
            "entries": [{"id": r.pop("_id"), **r} for r in rows],
        }

    def counts(self) -> dict[str, dict[str, dict[str, int]]]:
        """{item: {part: {outcome: n}}} in one pass over the ledger."""
        found: dict[str, dict[str, dict[str, int]]] = {}
        for row in self.db.repairs.aggregate(
            [
                {
                    "$group": {
                        "_id": {"item": "$item", "part": "$part", "outcome": "$outcome"},
                        "n": {"$sum": 1},
                    }
                }
            ]
        ):
            key = row["_id"]
            parts = found.setdefault(key["item"], {})
            parts.setdefault(key["part"], {})[key["outcome"]] = row["n"]
        return found

    def items(self) -> list[dict]:
        """The catalogue with live odds for every part."""
        counts = self.counts()
        result = []
        for item in ITEMS:
            by_part = counts.get(item.id, {})
            tried = sum(sum(c.values()) for c in by_part.values())
            fixed = sum(c.get("fixed", 0) for c in by_part.values())
            centre = (fixed + 1) / (tried + 2)
            result.append(
                {
                    "id": item.id,
                    "name": item.name,
                    "a_name": item.a_name,
                    "skill": item.skill,
                    "mains": item.mains,
                    "tried": tried,
                    "fixed": fixed,
                    "parts": [
                        {
                            "id": p.id,
                            "name": p.name,
                            "symptom": p.symptom,
                            "mend": p.mend,
                            "bring": p.bring,
                            "odds": odds(
                                by_part.get(p.id, {}).get("fixed", 0),
                                sum(by_part.get(p.id, {}).values()),
                                centre,
                            ).as_dict(),
                        }
                        for p in item.parts
                    ],
                }
            )
        return result

    def totals(self) -> dict:
        counts = self.counts()
        outcomes = {"fixed": 0, "advice": 0, "beyond": 0}
        kg = carbon = 0.0
        for item_id, by_part in counts.items():
            for by_outcome in by_part.values():
                for outcome, n in by_outcome.items():
                    outcomes[outcome] += n
                fixed = by_outcome.get("fixed", 0)
                kg += fixed * BY_ID[item_id].kg
                carbon += fixed * BY_ID[item_id].carbon
        first = next(iter(self.db.repairs.find({}, {"date": 1}).sort("date", 1).limit(1)), None)
        return {
            **outcomes,
            "tried": sum(outcomes.values()),
            "kg_kept": round(kg),
            "carbon_kept": round(carbon),
            "since": first["date"] if first else None,
        }

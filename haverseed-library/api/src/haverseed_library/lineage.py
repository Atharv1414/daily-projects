"""Family trees of seed. Every batch except a founder was grown from another batch."""

from __future__ import annotations

from pymongo.database import Database

from .errors import NotFound

MAX_GENERATIONS = 60


def ancestry(db: Database, batch_id: str) -> list[dict]:
    """The line from this batch back to the founder, nearest first, in one round trip."""
    pipeline = [
        {"$match": {"_id": batch_id}},
        {
            "$graphLookup": {
                "from": "batches",
                "startWith": "$parent",
                "connectFromField": "parent",
                "connectToField": "_id",
                "as": "ancestors",
                "maxDepth": MAX_GENERATIONS,
                "depthField": "steps",
            }
        },
    ]
    found = list(db.batches.aggregate(pipeline))
    if not found:
        raise NotFound(f"There is no batch {batch_id}.")
    batch = found[0]
    # $graphLookup returns a set in no particular order.
    ancestors = sorted(batch.pop("ancestors"), key=lambda a: a["steps"])
    return [_node(b) for b in [batch, *ancestors]]


def family_tree(db: Database, variety: str) -> dict:
    """Every batch of a variety as a flat list in which parents come before children."""
    founders = list(
        db.batches.aggregate(
            [
                {"$match": {"variety": variety, "parent": None}},
                {
                    "$graphLookup": {
                        "from": "batches",
                        "startWith": "$_id",
                        "connectFromField": "_id",
                        "connectToField": "parent",
                        "as": "descendants",
                        "maxDepth": MAX_GENERATIONS,
                    }
                },
            ]
        )
    )
    nodes = []
    for founder in founders:
        descendants = founder.pop("descendants")
        nodes += [founder, *descendants]
    nodes.sort(key=lambda b: (b["generation"], b["harvested"], b["_id"]))
    return {
        "variety": variety,
        "batches": [_node(b) for b in nodes],
        "generations": max((b["generation"] for b in nodes), default=0),
        "gardens": len({b["garden"] for b in nodes}),
    }


def living_lines(nodes: list[dict]) -> set[str]:
    """Batches with seed on the shelf, plus every ancestor that led to them."""
    parent = {n["id"]: n["parent"] for n in nodes}
    alive: set[str] = set()
    for node in nodes:
        if node["status"] != "shelf" or node["packets"] == 0:
            continue
        at: str | None = node["id"]
        while at is not None and at not in alive:
            alive.add(at)
            at = parent.get(at)
    return alive


def _node(batch: dict) -> dict:
    return {
        "id": batch["_id"],
        "parent": batch["parent"],
        "generation": batch["generation"],
        "harvested": batch["harvested"],
        "garden": batch["garden"],
        "packets": batch["packets"],
        "status": batch["status"],
        "note": batch.get("note", ""),
    }

"""Eighteen years of invented library history, the same for the same seed.

Each variety starts with one founder batch. Every year some gardens grow a batch that is still on
the shelf and bring seed back, so popular varieties branch and unpopular ones dwindle. From 2024
each returned batch is tied to a loan, as it is when the API records one.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from pymongo.database import Database

from .config import DEMO_LIBRARIAN_CARD, DEMO_MEMBER_CARD, DEMO_NEW_CARD
from .members import card_hash
from .science import germination_now
from .varieties import variety_documents

FIRST_RECORDED_SEASON = 2024
LIMIT = 6
PLACES = ["Nettle Row", "Canal Side", "Chapel Field", "The Brickyard", "Upper Ferrow", "Mill Hams"]
NAMES = [
    *["Ines", "Tom", "Parveen", "Wyn", "Agnes", "Dele", "Marek", "Sunita", "Joss", "Beth"],
    *["Callum", "Yusuf", "Moira", "Hana", "Rhys", "Olive", "Femi", "Kit", "Laszlo", "Greta"],
    *["Amir", "Nora", "Piotr", "Edie", "Sanjay", "Tess", "Ivo", "Maud", "Bram", "Zofia"],
]
NOTES = [
    "Best crop in years.",
    "Slugs took half, the rest did well.",
    "Grown up the shed.",
    "Wet August. Dried them on the boiler.",
    "Grown with Year 4.",
    "Short row but very true.",
    "",
    "",
    "",
    "",
]


def _members() -> list[dict]:
    people = [
        {
            "_id": f"M{i:03d}",
            "name": name,
            "garden": f"Plot {3 + i * 7 % 40}, {PLACES[i % len(PLACES)]}",
            "card_hash": card_hash(f"HAV-DEMO-{1000 + i}"),
            "role": "member",
        }
        for i, name in enumerate(NAMES)
    ]
    special = [
        ("M900", "Robin", "Fern Cottage", DEMO_MEMBER_CARD, "member"),
        ("M901", "Alex", "Moss Bank School", DEMO_NEW_CARD, "member"),
        ("M999", "The desk", "The Library", DEMO_LIBRARIAN_CARD, "librarian"),
    ]
    people += [
        {"_id": i, "name": n, "garden": g, "card_hash": card_hash(c), "role": r}
        for i, n, g, c, r in special
    ]
    return people


def _test(rng: random.Random, on: date, germination: float) -> dict:
    sown = rng.choice([25, 50, 50, 100])
    sprouted = sum(rng.random() < germination for _ in range(sown))
    return {"on": on.isoformat(), "sown": sown, "sprouted": sprouted}


def build_history(seed: int, today: date) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    varieties = variety_documents()
    members = _members()
    growers = [m for m in members if m["_id"] < "M900"]
    last_harvest = today.year if today.month >= 11 else today.year - 1
    batches: list[dict] = []
    lines: dict[tuple[str, int], list[dict]] = {}

    def line_for(member: dict, season: int, variety: dict, batch_id: str) -> str | None:
        """Adds a packet to the member's loan for the season; None when the loan is full."""
        loan = lines.setdefault((member["_id"], season), [])
        if len(loan) >= LIMIT or any(x["variety"] == variety["_id"] for x in loan):
            return None
        loan.append({"variety": variety["_id"], "name": variety["name"], "batch": batch_id})
        return f"L{season}-{member['_id']}"

    for variety in varieties:
        prefix = variety["_id"][:3].upper()
        count = 0

        def add(
            parent: dict | None,
            harvested: date,
            garden: str,
            *,
            kind: dict = variety,
            initials: str = prefix,
        ) -> dict:
            nonlocal count
            count += 1
            batch = {
                "_id": f"{initials}{harvested.year % 100:02d}-{count:02d}",
                "variety": kind["_id"],
                "parent": parent["_id"] if parent else None,
                "generation": parent["generation"] + 1 if parent else 0,
                "harvested": harvested.isoformat(),
                "garden": garden,
                "packets": rng.randint(4, 18),
                "status": "shelf",
                "verdict": "true",
                "reasons": [],
                "tests": [_test(rng, harvested + timedelta(days=40), rng.uniform(0.78, 0.97))],
                "note": rng.choice(NOTES),
                "season": harvested.year,
            }
            batches.append(batch)
            return batch

        own = [add(None, date(variety["founded"], 10, 4), "The donor's garden")]
        for year in range(variety["founded"] + 1, last_harvest + 1):
            # Only seed that still germinates can have been lent.
            lendable = [
                b
                for b in own
                if b["status"] == "shelf"
                and germination_now(1, year - b["season"], variety["half_life"]) > 0.55
            ]
            if not lendable:
                lendable = own[-1:]
            wanted = variety["popularity"] * rng.uniform(0.4, 1.9)
            number = int(wanted) + (rng.random() < wanted % 1)
            if year - own[-1]["season"] >= variety["half_life"] - 0.5:
                number = max(1, number)  # the library regrows a variety before it is lost
            for member in rng.sample(growers, number):
                parent = rng.choice(lendable[-5:])
                harvested = date(year, rng.choice([9, 10]), rng.randint(1, 28))
                loan = None
                if year >= FIRST_RECORDED_SEASON:
                    loan = line_for(member, year, variety, parent["_id"])
                    if loan is None:
                        continue
                child = add(parent, harvested, member["garden"])
                if loan:
                    child["loan"] = loan
                if rng.random() < 0.09:
                    child["status"], child["packets"] = "rejected", 0
                    child["verdict"] = "crossed"
                    child["note"] = "Came up mixed the next year."
                own.append(child)
        # Years of lending have emptied the older jars.
        for batch in own:
            age = last_harvest - batch["season"]
            if age > 2 or (age > 0 and rng.random() < 0.35):
                batch["packets"] = 0
        own_shelf = [b for b in own if b["status"] == "shelf"]
        if variety["popularity"] < 0.4:
            for batch in own_shelf:
                batch["packets"] = min(batch["packets"], 3)
        # Packets borrowed and never returned: about half of them, as in real seed libraries.
        for season in range(FIRST_RECORDED_SEASON, today.year + 1):
            for member in rng.sample(growers, min(6, round(variety["popularity"] * 3))):
                source = [b for b in own_shelf if b["season"] < season]
                if source:
                    line_for(member, season, variety, rng.choice(source[-3:])["_id"])

    by_id = {v["_id"]: v for v in varieties}
    newest: dict[str, dict] = {}
    for batch in batches:
        if batch["status"] == "shelf" and batch["season"] < last_harvest:
            newest[batch["variety"]] = batch
    robin = members[-3]
    for season, slugs in (
        (last_harvest, ["magpie-nell", "painted-drum", "harbour-red"]),
        (today.year, ["first-bell", "quakers-rest"]),
    ):
        for slug in slugs:
            line_for(robin, season, by_id[slug], newest[slug]["_id"])

    # Three harvests waiting on the librarian's desk.
    waiting = [
        ("captain-teal", "true", [], True),
        ("bishops-lantern", "check", ["Seed came from 3 plants. We ask for 5"], False),
        ("lanthorn", "true", [], False),
    ]
    for number, (slug, verdict, reasons, tested) in enumerate(waiting, start=1):
        parent = newest[slug]
        harvested = date(last_harvest, 10, 10 + number)
        batches.append(
            {
                "_id": f"W{last_harvest % 100:02d}-{number:02d}",
                "variety": slug,
                "parent": parent["_id"],
                "generation": parent["generation"] + 1,
                "harvested": harvested.isoformat(),
                "garden": growers[number]["garden"],
                "packets": 8 + number,
                "status": "quarantine",
                "verdict": verdict,
                "reasons": [f"{r} to keep the variety healthy." for r in reasons],
                "tests": [_test(rng, harvested + timedelta(days=60), 0.9)] if tested else [],
                "note": "",
                "season": last_harvest,
            }
        )

    loans, allowances = [], []
    for (member_id, season), packets in sorted(lines.items()):
        lent = date(season, 2, 1) + timedelta(days=rng.randint(0, 35))
        loans.append(
            {
                "_id": f"L{season}-{member_id}",
                "member": member_id,
                "season": season,
                "lent_on": lent.isoformat(),
                "lines": packets,
            }
        )
        allowances.append({"_id": f"{member_id}:{season}", "used": len(packets)})
    return {
        "varieties": varieties,
        "batches": batches,
        "members": members,
        "loans": loans,
        "allowances": allowances,
    }


def seed_database(db: Database, seed: int, today: date) -> dict[str, int]:
    history = build_history(seed, today)
    for name, documents in history.items():
        db[name].insert_many(documents)
    return {name: len(documents) for name, documents in history.items()}

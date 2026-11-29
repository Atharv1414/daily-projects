"""Seeded synthetic feeds from three fictional property portals, with a hidden ground truth.

Each true property may be listed on one, two or all three feeds, on different days, with each
feed's own formatting habits and errors. The hard cases are the ones real data has: neighbouring
houses on the same street at similar prices, flats in the same building, relistings under a new id,
missing postcodes, typos, abbreviations and wrong bedroom counts. The truth file lets us measure
precision and recall; the pipeline itself never reads it.
"""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

TOWNS = [
    ("LEEDS", "LS", 28),
    ("MANCHESTER", "M", 40),
    ("BRISTOL", "BS", 16),
    ("YORK", "YO", 32),
    ("CARDIFF", "CF", 24),
    ("NOTTINGHAM", "NG", 18),
    ("SHEFFIELD", "S", 36),
    ("NORWICH", "NR", 14),
]
STREET_STEMS = [
    "HYDE PARK",
    "VICTORIA",
    "STATION",
    "CHURCH",
    "MILL",
    "ALBERT",
    "QUEENS",
    "KINGSWAY",
    "PARK",
    "MEADOW",
    "ELM",
    "BEECH",
    "SAINT ANNS",
    "CASTLE",
    "MARKET",
    "WOODLAND",
    "ORCHARD",
    "CHAPEL",
    "BRIDGE",
    "GROVE",
    "SPRING",
    "HOLLY",
    "NORTH",
    "WESTFIELD",
    "ASH",
    "OAK",
    "CEDAR",
    "MAPLE",
]
STREET_TYPES = [
    "ROAD",
    "STREET",
    "AVENUE",
    "LANE",
    "DRIVE",
    "CLOSE",
    "CRESCENT",
    "GARDENS",
    "TERRACE",
]
SHORT = {
    "ROAD": "Rd",
    "STREET": "St",
    "AVENUE": "Ave",
    "LANE": "Ln",
    "DRIVE": "Dr",
    "CLOSE": "Cl",
    "CRESCENT": "Cres",
    "GARDENS": "Gdns",
    "TERRACE": "Terr",
    "SAINT": "St",
}
HOUSE_NAMES = [
    "ROSE COTTAGE",
    "THE OLD BAKERY",
    "WILLOW HOUSE",
    "THE LODGE",
    "IVY COTTAGE",
    "BRAMBLES",
]
TYPES = ["detached", "semi-detached", "terraced", "flat", "bungalow"]
FEED_START = date(2025, 11, 3)
AGENTS = ["Fairweather & Co", "Kestrel Homes", "Northgate Estates", "Brook Lettings & Sales"]


@dataclass
class TrueProperty:
    property_id: int
    flat: str | None
    number: str | None
    name: str | None
    street: str
    town: str
    postcode: str
    bedrooms: int
    ptype: str
    price_pence: int


def _postcode(rng: random.Random, area: str, districts: int, street_index: int) -> str:
    # Each street sits in one postcode unit, as most short UK streets do.
    district = 1 + street_index % districts
    sector = street_index % 10
    letters = "ABDEFGHJLNPQRSTUWXYZ"
    unit = letters[street_index % 20] + letters[(street_index * 7) % 20]
    return f"{area}{district} {sector}{unit}"


def make_properties(n: int, rng: random.Random) -> list[TrueProperty]:
    props: list[TrueProperty] = []
    street_index = 0
    while len(props) < n:
        town, area, districts = rng.choice(TOWNS)
        street = f"{rng.choice(STREET_STEMS)} {rng.choice(STREET_TYPES)}"
        postcode = _postcode(rng, area, districts, street_index)
        street_index += 1
        base_price = rng.choice([140, 185, 230, 275, 320, 410, 560]) * 1_000_00
        # Several homes per street so neighbours compete with each other in matching. Each building
        # gets its own number; flats share their building's number.
        numbers = iter(rng.sample(range(1, 120), 12))
        for _house in range(rng.randint(2, 9)):
            if len(props) >= n:
                break
            ptype = rng.choice(TYPES)
            if ptype == "flat":
                building = str(next(numbers))
                for flat in range(1, rng.randint(2, 5)):
                    props.append(
                        TrueProperty(
                            len(props) + 1,
                            str(flat),
                            building,
                            None,
                            street,
                            town,
                            postcode,
                            rng.choice([1, 1, 2, 2, 3]),
                            ptype,
                            int(base_price * rng.uniform(0.45, 0.7)) // 100_000 * 100_000,
                        )
                    )
                continue
            named = rng.random() < 0.05
            props.append(
                TrueProperty(
                    len(props) + 1,
                    None,
                    None if named else str(next(numbers)),
                    rng.choice(HOUSE_NAMES) if named else None,
                    street,
                    town,
                    postcode,
                    rng.choice([2, 3, 3, 4, 5]),
                    ptype,
                    int(base_price * rng.uniform(0.85, 1.25)) // 500_000 * 500_000,
                )
            )
    return props[:n]


def _typo(rng: random.Random, word: str) -> str:
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 2)
    return word[:i] + word[i + 1] + word[i] + word[i + 2 :]


def _street_variant(rng: random.Random, street: str, sloppy: float) -> str:
    words = street.split()
    if rng.random() < sloppy:
        words = [SHORT.get(w, w) for w in words]
    if rng.random() < sloppy / 4:
        words[0] = _typo(rng, words[0])
    text = " ".join(words)
    return text.title() if rng.random() < 0.7 else text


def _first_line(rng: random.Random, p: TrueProperty, street: str) -> str:
    if p.flat:
        if rng.random() < 0.3:
            return f"{p.number}{chr(64 + int(p.flat))} {street}"  # 14A instead of Flat 1, 14
        return f"Flat {p.flat}, {p.number} {street}"
    return f"{p.number or p.name.title()} {street}" if p.number else f"{p.name.title()}, {street}"


@dataclass
class Appearance:
    source: str
    source_id: str
    property: TrueProperty
    first_day: int
    price_cut_day: int | None
    relist_day: int | None


def _plan(props: list[TrueProperty], days: int, rng: random.Random) -> list[Appearance]:
    plan: list[Appearance] = []
    for p in props:
        sources = [
            s
            for s, chance in (("homefinder", 0.8), ("nestwise", 0.65), ("agent", 0.35))
            if rng.random() < chance
        ] or ["homefinder"]
        start = rng.randint(1, days)
        for source in sources:
            first = min(days, start + rng.randint(0, 2))
            cut = first + rng.randint(1, 3) if rng.random() < 0.25 else None
            relist = (
                first + rng.randint(1, 3) if source != "agent" and rng.random() < 0.06 else None
            )
            plan.append(
                Appearance(
                    source,
                    f"{source[:2].upper()}{rng.randrange(10**7, 10**8)}",
                    p,
                    first,
                    cut,
                    relist,
                )
            )
    return plan


def generate(
    out_dir: Path, properties: int = 8_000, days: int = 5, seed: int = 7
) -> dict[str, int]:
    """Writes day folders of feeds plus truth.csv. Returns counts for the README and tests."""
    rng = random.Random(seed)
    props = make_properties(properties, rng)
    plan = _plan(props, days, rng)
    start = FEED_START
    out_dir.mkdir(parents=True, exist_ok=True)
    truth: list[tuple[str, int]] = []
    rows = 0

    for day in range(1, days + 1):
        folder = out_dir / f"day={day:02d}"
        folder.mkdir(exist_ok=True)
        feed_date = start + timedelta(days=day - 1)
        live = [a for a in plan if a.first_day <= day]
        by_source: dict[str, list[dict]] = {"homefinder": [], "nestwise": [], "agent": []}
        for a in live:
            p = a.property
            source_id = a.source_id + ("R" if a.relist_day and day >= a.relist_day else "")
            price = p.price_pence
            if a.price_cut_day and day >= a.price_cut_day:
                price = int(price * 0.95) // 100_000 * 100_000
            # A feed formats its own listing the same way every day, so formatting is drawn from a
            # generator seeded by the listing; only price and status change from day to day.
            own = random.Random(f"{seed}:{a.source_id}")
            sloppy = {"homefinder": 0.5, "nestwise": 0.3, "agent": 0.1}[a.source]
            line = _first_line(own, p, _street_variant(own, p.street, sloppy))
            beds = p.bedrooms + (own.choice([-1, 1]) if own.random() < 0.05 else 0)
            gap = {"homefinder": 0.08, "nestwise": 0.02, "agent": 0.0}[a.source]
            postcode = None if own.random() < gap else p.postcode
            by_source[a.source].append(
                {
                    "id": source_id,
                    "line": line,
                    "town": p.town.title(),
                    "postcode": postcode,
                    "price": price,
                    "beds": max(0, beds),
                    "type": p.ptype,
                    "agent": own.choice(AGENTS),
                    "status": "under_offer" if day == days and rng.random() < 0.1 else "for_sale",
                }
            )
            truth.append((f"{a.source}:{source_id}", p.property_id))

        rows += _write_homefinder(
            folder / "homefinder.csv", by_source["homefinder"], feed_date, rng
        )
        rows += _write_nestwise(folder / "nestwise.jsonl", by_source["nestwise"], feed_date, rng)
        rows += _write_agent(folder / "agent.xml", by_source["agent"], feed_date)

    with (out_dir / "truth.csv").open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["listing_id", "property_id"])
        writer.writerows(sorted(set(truth)))
    return {"properties": len(props), "appearances": len(plan), "rows": rows}


def _write_homefinder(path: Path, rows: list[dict], feed_date: date, rng: random.Random) -> int:
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "listing_ref",
                "display_address",
                "asking_price",
                "beds",
                "property_type",
                "status",
                "branch",
            ]
        )
        for r in rows:
            address = f"{r['line']}, {r['town']}" + (f" {r['postcode']}" if r["postcode"] else "")
            writer.writerow(
                [
                    r["id"],
                    address,
                    f"£{r['price'] // 100:,}",
                    r["beds"],
                    r["type"].title(),
                    r["status"],
                    r["agent"],
                ]
            )
        # A few broken rows every day, as real exports have.
        writer.writerow(["HF-BROKEN", "", "POA", "", "", "for_sale", ""])
        writer.writerow(
            [
                f"HF{rng.randrange(10**6)}",
                "12 Nowhere Rd, Leeds",
                "£0",
                "3",
                "Terraced",
                "for_sale",
                "",
            ]
        )
    return len(rows) + 2


def _write_nestwise(path: Path, rows: list[dict], feed_date: date, rng: random.Random) -> int:
    with path.open("w") as fh:
        for r in rows:
            fh.write(
                json.dumps(
                    {
                        "listingId": r["id"],
                        "capturedAt": feed_date.isoformat(),
                        "address": {
                            "line1": r["line"],
                            "town": r["town"].upper(),
                            "postcode": r["postcode"],
                        },
                        "price": {
                            "amountPence": r["price"],
                            "qualifier": "offers_over" if rng.random() < 0.2 else None,
                        },
                        "bedrooms": r["beds"],
                        "propertyType": r["type"].upper().replace("-", " "),
                        "status": r["status"],
                    }
                )
                + "\n"
            )
        fh.write('{"listingId": "NW-BAD", "address": {"line1": "x"}, "price": {}}\n')
        fh.write("not json at all\n")
    return len(rows) + 2


def _write_agent(path: Path, rows: list[dict], feed_date: date) -> int:
    with path.open("w") as fh:
        fh.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<feed date="{feed_date.isoformat()}">\n')
        for r in rows:
            fh.write(
                f'  <property ref="{escape(r["id"])}" status="{r["status"]}">'
                f"<address>{escape(r['line'])}</address><town>{escape(r['town'])}</town>"
                f"<postcode>{escape(r['postcode'] or '')}</postcode>"
                f'<price currency="GBP">{r["price"] / 100:.2f}</price>'
                f"<bedrooms>{r['beds']}</bedrooms>"
                f"<type>{r['type']}</type><branch>{escape(r['agent'])}</branch></property>\n"
            )
        fh.write("</feed>\n")
    return len(rows)

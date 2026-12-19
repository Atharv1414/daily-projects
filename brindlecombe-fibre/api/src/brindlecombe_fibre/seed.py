"""Seeded synthetic town: Brindlecombe (invented), its eight cabinet areas, about 1,900
premises on 46 streets, and three and a half months of pledges.

The numbers are chosen to make the business rules visible:

* Market Square is already live; Tannery Row is confirmed with a build month booked;
* Station Hill is exactly one pledge short of its take-up threshold (funding already met),
  so the demo pledge in the README and the contract triggers its build;
* the rural areas need far more take-up because a rural premise costs about six times as
  much to reach, even with vouchers.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from . import domain
from .config import Settings
from .db import areas, build_months, pledges, premises, streets
from .security import new_code, new_reference, withdraw_hash

SEED_START = date(2026, 9, 1)
SEED_TODAY = date(2026, 12, 19)
SEED_WITHDRAW_CODE = "DEMO42"  # every seeded pledge shares this code, for demos only


@dataclass(frozen=True)
class AreaSeed:
    code: str
    name: str
    blurb: str
    outward: str
    rural: bool
    shape: str
    label: tuple[int, int]
    streets: tuple[str, ...]
    per_street: tuple[int, int]
    business_share: float
    cost_per_premise: int  # pounds
    target: float  # share of premises pledged by SEED_TODAY ("exact" handled below)
    status: str = "gathering"


AREAS: tuple[AreaSeed, ...] = (
    AreaSeed(
        "BC-01",
        "Market Square",
        "The old centre: shops, flats over shops and the library.",
        "BC1",
        False,
        "300,200 420,180 470,260 430,330 320,340 280,270",
        (375, 262),
        ("Market Square", "Sheep Street", "Chapel Row", "Bridge Street", "Bell Yard"),
        (40, 70),
        0.22,
        290,
        0.58,
        "live",
    ),
    AreaSeed(
        "BC-02",
        "Tannery Row",
        "Victorian terraces between the river and the old tannery.",
        "BC1",
        False,
        "170,190 300,200 280,270 320,340 220,360 150,290",
        (232, 280),
        ("Tannery Row", "Hide Lane", "Weavers Walk", "Albert Terrace", "Riverside"),
        (45, 75),
        0.04,
        310,
        0.41,
        "confirmed",
    ),
    AreaSeed(
        "BC-03",
        "Station Hill",
        "Semis and the 1930s streets climbing up from the station.",
        "BC2",
        False,
        "420,180 560,120 640,200 590,280 470,260",
        (532, 208),
        (
            "Station Hill",
            "Railway Cottages",
            "Signal Rise",
            "Goods Yard Road",
            "Vale View",
            "Linden Avenue",
        ),
        (35, 60),
        0.05,
        300,
        -1.0,
    ),
    AreaSeed(
        "BC-04",
        "Millbrook",
        "Post-war estate either side of the mill leat.",
        "BC2",
        False,
        "320,340 430,330 500,420 420,500 300,470",
        (398, 415),
        (
            "Millbrook Road",
            "Leat Close",
            "Sluice Gate",
            "Otter Way",
            "Kingfisher Drive",
            "Meadow Bank",
        ),
        (40, 70),
        0.03,
        340,
        0.22,
    ),
    AreaSeed(
        "BC-05",
        "Upper Brindle",
        "The hill village above the town, and its outlying farms.",
        "BC3",
        True,
        "170,190 230,60 420,40 560,120 420,180 300,200",
        (365, 118),
        ("The Green", "Church Lane", "Top Road", "Brindle Farm Lane", "Quarry Hill", "Well Close"),
        (12, 30),
        0.08,
        1950,
        0.40,
    ),
    AreaSeed(
        "BC-06",
        "Coldharbour",
        "Scattered farms, holiday lets and a caravan park.",
        "BC3",
        True,
        "40,120 230,60 170,190 150,290 220,360 60,420",
        (118, 255),
        ("Coldharbour Lane", "Wether Down", "Fox Covert", "Long Drove", "Moor End"),
        (8, 20),
        0.12,
        2400,
        0.29,
    ),
    AreaSeed(
        "BC-07",
        "Kingsmead",
        "New-build estate on the Kingsmead fields, finished 2024.",
        "BC2",
        False,
        "470,260 590,280 640,200 760,260 720,420 500,420 430,330",
        (600, 342),
        (
            "Kingsmead Way",
            "Harvest Close",
            "Barley Rise",
            "Wheatsheaf Drive",
            "Ploughmans Walk",
            "Thresher Court",
            "Granary Square",
        ),
        (35, 65),
        0.02,
        260,
        0.27,
    ),
    AreaSeed(
        "BC-08",
        "Wharf & Canal",
        "Canal-side workshops, the business park and boat moorings.",
        "BC4",
        False,
        "60,420 220,360 320,340 300,470 160,520",
        (200, 442),
        (
            "Wharf Street",
            "Canal Side",
            "Lock Keepers",
            "Basin Road",
            "Enterprise Park",
            "Towpath Mews",
        ),
        (20, 45),
        0.45,
        420,
        0.24,
    ),
)

HOUSE_NAMES = (
    "The Old Forge",
    "Ivy Cottage",
    "Rose Cottage",
    "The Granary",
    "Lower Barn",
    "Orchard House",
    "The Old School",
    "Mill House",
    "Holly Barn",
    "Pound Cottage",
)
BUSINESS_NAMES = ("Unit", "Studio", "Workshop")


def _street_path(rng: random.Random, label: tuple[int, int], i: int, n: int) -> str:
    angle_step = 180 // max(1, n)
    cx, cy = label
    ox, oy = rng.randint(-34, 34), rng.randint(-30, 30)
    length = rng.randint(26, 46)
    a = math.radians(i * angle_step + rng.randint(-15, 15))
    x1, y1 = cx + ox - length * math.cos(a) / 2, cy + oy - length * math.sin(a) / 2
    x2, y2 = cx + ox + length * math.cos(a) / 2, cy + oy + length * math.sin(a) / 2
    return f"{x1:.0f},{y1:.0f} {x2:.0f},{y2:.0f}"


def _pledge_day(rng: random.Random, start: date, end: date) -> date:
    """Pledges ramp up as the campaign gets going: density grows towards the end."""
    span = (end - start).days
    return start + timedelta(days=int(span * rng.random() ** 0.6))


def seed(engine: Engine, settings: Settings, seed_value: int = 2026) -> dict:
    rng = random.Random(seed_value)
    today = settings.clock()
    with engine.begin() as conn:
        if conn.execute(select(func.count()).select_from(areas)).scalar_one():
            return {"seeded": False}
        # 24 months of build slots from next month: the civils crews' capacity.
        y, m = today.year, today.month
        for _ in range(24):
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
            conn.execute(
                build_months.insert().values(
                    month=f"{y:04d}-{m:02d}", capacity=settings.crews_per_month, booked=0
                )
            )
        premise_id = 100_023_400_000
        street_id = 0
        used_postcodes: set[str] = set()
        stats = {"areas": 0, "streets": 0, "premises": 0, "pledges": 0}
        for idx, a in enumerate(AREAS, start=1):
            area_premises: list[tuple[int, str, bool]] = []
            street_rows = []
            for s_i, s_name in enumerate(a.streets):
                street_id += 1
                while True:
                    letters = "ABDEFGHJLNPQRSTUWXYZ"
                    inward = f"{rng.randint(1, 9)}{rng.choice(letters)}{rng.choice(letters)}"
                    postcode = f"{a.outward} {inward}"
                    if postcode not in used_postcodes:
                        used_postcodes.add(postcode)
                        break
                street_rows.append(
                    {
                        "id": street_id,
                        "area_id": idx,
                        "name": s_name,
                        "postcode": postcode,
                        "path": _street_path(rng, a.label, s_i, len(a.streets)),
                    }
                )
                n = rng.randint(*a.per_street)
                for k in range(1, n + 1):
                    premise_id += rng.randint(1, 40)
                    business = rng.random() < a.business_share
                    if business:
                        label = f"{rng.choice(BUSINESS_NAMES)} {k}, {s_name}"
                    elif a.rural and rng.random() < 0.3:
                        label = f"{rng.choice(HOUSE_NAMES)}, {s_name}"
                    else:
                        label = str(k)
                    kind = domain.PremiseKind.BUSINESS if business else domain.PremiseKind.HOME
                    area_premises.append((premise_id, kind.value, business))
                    stats["premises"] += 1
                    prem_row = {
                        "id": premise_id,
                        "street_id": street_id,
                        "area_id": idx,
                        "label": label,
                        "sort_key": k,
                        "kind": kind.value,
                        "rural": int(a.rural),
                    }
                    street_rows[-1].setdefault("_premises", []).append(prem_row)
            build_cost = len(area_premises) * a.cost_per_premise * 100
            conn.execute(
                areas.insert().values(
                    id=idx,
                    code=a.code,
                    name=a.name,
                    blurb=a.blurb,
                    rural=int(a.rural),
                    shape=a.shape,
                    label_x=a.label[0],
                    label_y=a.label[1],
                    build_cost_pence=build_cost,
                    premises_count=len(area_premises),
                    status="gathering",
                )
            )
            for row in street_rows:
                prem_rows = row.pop("_premises")
                conn.execute(streets.insert().values(**row))
                conn.execute(premises.insert(), prem_rows)
            stats["areas"] += 1
            stats["streets"] += len(street_rows)

            # Pledges. Station Hill is set to exactly one short of the take-up threshold.
            total = len(area_premises)
            if a.target < 0:
                wanted = domain._ceil(domain.RULES.take_up_threshold * total) - 1
            else:
                wanted = round(a.target * total)
            chosen = rng.sample(area_premises, wanted)
            pledge_rows, monthly, vouchers = [], 0, 0
            for pid, kind_value, business in chosen:
                kind = domain.PremiseKind(kind_value)
                options = [p for p in domain.PLANS if domain.plan_allowed(p, kind)]
                plan = options[-1] if business else rng.choices(options, weights=(3, 5, 2))[0]
                voucher = domain.voucher_pence(kind, a.rural)
                ref = new_reference(rng)
                n = stats["pledges"] + 1
                pledge_rows.append(
                    {
                        "id": ref,
                        "premise_id": pid,
                        "active_premise_id": pid,
                        "area_id": idx,
                        "plan_code": plan.code,
                        "monthly_pence": plan.monthly_pence,
                        "voucher_pence": voucher,
                        "name": f"Resident {n:04d}",
                        "email": f"resident{n:04d}@example.org",
                        "pledged_on": _pledge_day(rng, SEED_START, today - timedelta(days=1)),
                        "withdrawn_on": None,
                        "withdraw_hash": withdraw_hash(settings.secret, ref, SEED_WITHDRAW_CODE),
                    }
                )
                monthly += plan.monthly_pence
                vouchers += voucher
                stats["pledges"] += 1
            # A few people change their minds: withdrawn pledges stay for the record.
            spare = [p for p in area_premises if p not in chosen]
            for pid, kind_value, _business in rng.sample(spare, min(len(spare), total // 40)):
                ref = new_reference(rng)
                pledged_on = _pledge_day(rng, SEED_START, today - timedelta(days=10))
                pledge_rows.append(
                    {
                        "id": ref,
                        "premise_id": pid,
                        "active_premise_id": None,
                        "area_id": idx,
                        "plan_code": "town-500",
                        "monthly_pence": 3300,
                        "voucher_pence": domain.voucher_pence(
                            domain.PremiseKind(kind_value), a.rural
                        ),
                        "name": "Former Pledger",
                        "email": f"former{pid % 10_000:04d}@example.org",
                        "pledged_on": pledged_on,
                        "withdrawn_on": pledged_on + timedelta(days=rng.randint(1, 9)),
                        "withdraw_hash": withdraw_hash(settings.secret, ref, new_code(6)),
                    }
                )
            if pledge_rows:
                conn.execute(pledges.insert(), pledge_rows)
            values: dict = {
                "pledged_count": wanted,
                "pledged_monthly_pence": monthly,
                "voucher_pence": vouchers,
            }
            if a.status == "live":
                values |= {"status": "live", "confirmed_on": date(2026, 3, 2)}
            elif a.status == "confirmed":
                first_month = f"{today.year + (today.month == 12):04d}-{today.month % 12 + 1:02d}"
                values |= {
                    "status": "confirmed",
                    "confirmed_on": today - timedelta(days=21),
                    "build_month": first_month,
                }
                conn.execute(
                    build_months.update()
                    .where(build_months.c.month == first_month)
                    .values(booked=build_months.c.booked + 1)
                )
            conn.execute(areas.update().where(areas.c.id == idx).values(**values))
    return {"seeded": True, **stats}

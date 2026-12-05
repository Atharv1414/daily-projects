"""A seeded, in-memory hotel group: four venues, their function rooms, bedrooms and menus,
with bookings already in the diary. Deterministic for a given seed."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from .domain import FunctionRoom, Menu, Venue

SEASON_START = date(2027, 1, 4)
SEASON_DAYS = 120


def _menus(prefix: str, base: int) -> list[Menu]:
    return [
        Menu(
            id=f"{prefix}-M1",
            name="Yorkshire Table",
            price_pence=base,
            suitable_for=["vegetarian", "nut_free"],
            contains=["gluten", "dairy", "egg"],
        ),
        Menu(
            id=f"{prefix}-M2",
            name="Garden Feast",
            price_pence=base + 400,
            suitable_for=["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"],
            contains=["soya", "celery"],
        ),
        Menu(
            id=f"{prefix}-M3",
            name="Coast and Moor",
            price_pence=base + 1200,
            suitable_for=["gluten_free", "nut_free"],
            contains=["fish", "crustaceans", "dairy"],
        ),
        Menu(
            id=f"{prefix}-M4",
            name="Celebration (halal certified)",
            price_pence=base + 900,
            suitable_for=["halal", "nut_free", "vegetarian"],
            contains=["gluten", "dairy"],
        ),
    ]


def _venues() -> list[Venue]:
    def room(rid, name, theatre, classroom, cabaret, banquet, boardroom, hire, minimum):
        return FunctionRoom(
            id=rid,
            name=name,
            hire_pence=hire,
            minimum_spend_pence=minimum,
            capacity={
                "theatre": theatre,
                "classroom": classroom,
                "cabaret": cabaret,
                "banquet": banquet,
                "boardroom": boardroom,
            },
        )

    return [
        Venue(
            id="LDS",
            name="Calder Leeds Dock",
            city="Leeds",
            bedrooms=120,
            ddr_pence=5400,
            bedroom_pence=12900,
            menus=_menus("LDS", 3800),
            rooms=[
                room("LDS-WHARF", "Wharf Suite", 220, 120, 120, 160, 0, 180000, 500000),
                room("LDS-MILL", "Mill Room", 80, 45, 48, 60, 30, 60000, 150000),
                room("LDS-LOCK", "Lock Boardroom", 0, 0, 0, 0, 16, 30000, 0),
            ],
        ),
        Venue(
            id="YRK",
            name="Calder York Minster Yard",
            city="York",
            bedrooms=90,
            ddr_pence=6200,
            bedroom_pence=14900,
            menus=_menus("YRK", 4400),
            rooms=[
                room("YRK-ASSEMBLY", "Assembly Hall", 300, 160, 180, 240, 0, 250000, 600000),
                room("YRK-CHAPTER", "Chapter Room", 60, 36, 40, 48, 24, 50000, 120000),
            ],
        ),
        Venue(
            id="HGT",
            name="Calder Harrogate Spa",
            city="Harrogate",
            bedrooms=70,
            ddr_pence=5800,
            bedroom_pence=13900,
            menus=_menus("HGT", 4200),
            rooms=[
                room("HGT-PUMP", "Pump Room", 150, 90, 96, 120, 0, 140000, 400000),
                room("HGT-VALLEY", "Valley Room", 40, 24, 24, 30, 20, 35000, 80000),
            ],
        ),
        Venue(
            id="MAN",
            name="Calder Manchester Ancoats",
            city="Manchester",
            bedrooms=140,
            ddr_pence=5600,
            bedroom_pence=13400,
            menus=_menus("MAN", 4000),
            rooms=[
                room("MAN-LOOM", "Loom Hall", 180, 100, 110, 140, 0, 160000, 450000),
                room("MAN-SPIN", "Spinner Room", 50, 30, 32, 40, 22, 45000, 100000),
            ],
        ),
    ]


@dataclass
class Hold:
    id: str
    venue_id: str
    room_id: str
    dates: list[date]
    bedrooms: int


@dataclass
class Inventory:
    venues: dict[str, Venue]
    room_booked: set[tuple[str, date]]  # (room id, day) already sold
    bedrooms_sold: dict[tuple[str, date], int]  # (venue id, night) -> rooms already sold
    holds: list[Hold] = field(default_factory=list)

    @classmethod
    def seeded(cls, seed: int = 7) -> Inventory:
        rng = random.Random(seed)
        venues = {v.id: v for v in _venues()}
        booked: set[tuple[str, date]] = set()
        sold: dict[tuple[str, date], int] = {}
        for i in range(SEASON_DAYS):
            day = SEASON_START + timedelta(days=i)
            weekday = day.weekday()
            for v in venues.values():
                # Midweek business demand, Saturday leisure demand, quiet Sundays.
                base = {0: 0.55, 1: 0.75, 2: 0.8, 3: 0.75, 4: 0.6, 5: 0.85, 6: 0.35}[weekday]
                occupancy = min(1.0, max(0.1, rng.gauss(base, 0.12)))
                sold[(v.id, day)] = round(v.bedrooms * occupancy)
                for r in v.rooms:
                    if rng.random() < (0.35 if weekday < 5 else 0.5):
                        booked.add((r.id, day))
        return cls(venues, booked, sold)

    def venue(self, venue_id: str) -> Venue:
        return self.venues[venue_id]

    def room(self, room_id: str) -> tuple[Venue, FunctionRoom]:
        for v in self.venues.values():
            for r in v.rooms:
                if r.id == room_id:
                    return v, r
        raise KeyError(room_id)

    def room_free(self, room_id: str, days: list[date]) -> bool:
        held = {(h.room_id, d) for h in self.holds for d in h.dates}
        return all((room_id, d) not in self.room_booked and (room_id, d) not in held for d in days)

    def bedrooms_free(self, venue_id: str, night: date) -> int:
        held = sum(h.bedrooms for h in self.holds if h.venue_id == venue_id and night in h.dates)
        sold = self.bedrooms_sold.get((venue_id, night))
        if sold is None:  # outside the diary we model: treat as unknown, so nothing is free
            return 0
        return self.venues[venue_id].bedrooms - sold - held

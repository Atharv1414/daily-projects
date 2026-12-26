"""What the clinic offers, who works there and which rooms it has. All invented.

Times of day are counted in quarters of an hour from midnight, so 36 is 09:00.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

QUARTER_MINUTES = 15


@dataclass(frozen=True)
class Service:
    code: str
    name: str
    quarters: int
    price_pounds: int
    skill: str
    room_kinds: tuple[str, ...]
    # A second visit booked together with this one, and the days between the two.
    follow_up: str | None = None
    follow_up_days: tuple[int, int] = (0, 0)
    on_its_own: bool = True

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "name": self.name,
            "quarters": self.quarters,
            "price_pounds": self.price_pounds,
            "skill": self.skill,
            "room_kinds": list(self.room_kinds),
            "follow_up": self.follow_up,
            "follow_up_days": list(self.follow_up_days),
            "on_its_own": self.on_its_own,
        }


@dataclass(frozen=True)
class Clinician:
    id: int
    name: str
    role: str
    skills: tuple[str, ...]
    # weekday (Monday is 0) -> (start, end) in quarters
    rota: dict[int, tuple[int, int]]
    lunch: tuple[int, int] = (50, 53)  # 12:30 to 13:15

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "skills": list(self.skills),
            "rota": {str(day): list(hours) for day, hours in self.rota.items()},
            "lunch": list(self.lunch),
        }


@dataclass(frozen=True)
class Room:
    id: int
    name: str
    kind: str

    def as_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "kind": self.kind}


SERVICES: dict[str, Service] = {
    s.code: s
    for s in (
        Service("check", "Hearing check", 3, 45, "assess", ("booth",)),
        Service("wax", "Ear wax removal", 2, 60, "wax", ("treatment",)),
        Service(
            "fitting",
            "Hearing aid fitting",
            4,
            0,
            "fit",
            ("consulting", "booth"),  # the booth is what runs out, so it comes second
            follow_up="review",
            follow_up_days=(14, 28),
        ),
        Service("review", "Follow-up review", 2, 0, "fit", ("consulting",), on_its_own=False),
        Service("tinnitus", "Tinnitus consultation", 4, 70, "tinnitus", ("consulting",)),
    )
}

_FULL = (36, 68)  # 09:00 to 17:00
STAFF: tuple[Clinician, ...] = (
    Clinician(
        1,
        "Odile Fairweather",
        "Lead audiologist",
        ("assess", "fit", "tinnitus"),
        {0: _FULL, 1: _FULL, 3: _FULL, 4: (36, 56)},
    ),
    Clinician(
        2,
        "Tomasz Greenhalgh",
        "Audiologist",
        ("assess", "fit"),
        {1: _FULL, 2: _FULL, 3: (48, 76), 5: (36, 52)},
        lunch=(54, 57),
    ),
    Clinician(
        3,
        "Bernadette Osei",
        "Hearing care assistant",
        ("assess", "wax"),
        {0: _FULL, 2: _FULL, 4: _FULL, 5: (36, 52)},
        lunch=(48, 51),
    ),
)
ROOMS: tuple[Room, ...] = (
    Room(1, "The booth", "booth"),
    Room(2, "Garden room", "consulting"),
    Room(3, "Treatment room", "treatment"),
)
CLOSED: frozenset[date] = frozenset(
    {
        date(2026, 12, 25),
        date(2026, 12, 26),
        date(2026, 12, 28),
        date(2027, 1, 1),
        date(2027, 3, 26),
        date(2027, 3, 29),
        date(2027, 5, 3),
        date(2027, 5, 31),
    }
)

STAFF_BY_ID = {s.id: s for s in STAFF}
ROOMS_BY_ID = {r.id: r for r in ROOMS}


def as_dict() -> dict:
    return {
        "services": [s.as_dict() for s in SERVICES.values()],
        "staff": [s.as_dict() for s in STAFF],
        "rooms": [r.as_dict() for r in ROOMS],
        "closed": sorted(d.isoformat() for d in CLOSED),
    }


def clock_text(quarter: int) -> str:
    return f"{quarter // 4:02d}:{quarter % 4 * QUARTER_MINUTES:02d}"

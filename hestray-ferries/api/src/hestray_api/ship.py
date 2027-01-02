"""The ship, its ports, what may drive on and what it costs. Lengths are in centimetres."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Port:
    code: str
    name: str
    blurb: str


@dataclass(frozen=True)
class Lane:
    number: int
    length: int
    height: int  # headroom


@dataclass(frozen=True)
class VehicleType:
    code: str
    name: str
    length: int  # a typical one, which the customer can correct
    height: int
    shortest: int
    longest: int


PORTS = (
    Port("KIL", "Kilvarra", "The mainland pier, twenty minutes from the railway station."),
    Port("HES", "Hestray", "Shop, school, one pub and the only petrol pump."),
    Port("HSK", "Outer Hesk", "Nineteen people, four thousand puffins, no traffic lights."),
)

LANES = (  # the deck narrows at the closed end, so the outer lanes are shorter and lower
    Lane(1, 2750, 225),
    Lane(2, 3250, 440),
    Lane(3, 3250, 440),
    Lane(4, 2500, 225),
)
GAP = 40  # room to open a door and for the crew to walk between bumpers
MOST_PASSENGERS = 95  # the safety certificate

VEHICLES = {
    v.code: v
    for v in (
        VehicleType("motorbike", "Motorbike", 225, 140, 150, 300),
        VehicleType("car", "Car", 450, 165, 250, 560),
        VehicleType("roofbox", "Car with a roof box or bikes", 470, 215, 250, 600),
        VehicleType("van", "Van", 560, 255, 400, 750),
        VehicleType("camper", "Campervan", 600, 280, 400, 900),
        VehicleType("caravan", "Car and caravan", 1150, 265, 700, 1400),
        VehicleType("lorry", "Lorry", 1050, 370, 600, 1650),
    )
}
TALLEST = 430


def route(direction: str) -> tuple[str, str, str]:
    codes = tuple(p.code for p in PORTS)
    return codes if direction == "out" else codes[::-1]  # type: ignore[return-value]


def stops(direction: str, origin: str, destination: str) -> tuple[int, int] | None:
    """Where on the route somebody gets on and off, or None if this sailing goes the wrong way."""
    calls = route(direction)
    if origin not in calls or destination not in calls:
        return None
    board, alight = calls.index(origin), calls.index(destination)
    return (board, alight) if board < alight else None


def fare_pence(legs: int, passengers: int, vehicle_length: int | None) -> int:
    """Per person, plus the vehicle by length. The second leg of a through journey costs less."""
    person = 420 if legs == 1 else 690
    if vehicle_length is None:
        return person * passengers
    if vehicle_length <= 300:
        vehicle = 600
    else:
        metres_over = max(0, -(-(vehicle_length - 500) // 100))  # every metre started
        vehicle = 1480 + 310 * metres_over
    if legs == 2:
        vehicle = vehicle * 8 // 5
    return person * passengers + vehicle

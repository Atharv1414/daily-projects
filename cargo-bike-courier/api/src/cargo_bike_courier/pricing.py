"""The tariff and the price calculation. Integer pence throughout, never floats.

``web/src/lib/pricing.js`` is a line-for-line port; both are tested against the cases in
``contract/contract.json`` so the price on screen is the price on the invoice.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .errors import InvalidParcel
from .network import Route, easiest_route, shortest_route

TARIFF: dict[str, Any] = {
    "base_pence": 450,
    "per_100m_pence": 10,
    "per_climb_m_pence": 6,
    "per_extra_kg_pence": 20,
    "vat_percent": 20,
    "rider_share_percent": 72,
    "van_g_co2e_per_km": 250,
    "sizes": {
        "envelope": {
            "label": "Envelope or small packet",
            "max_kg": 2,
            "included_kg": 2,
            "surcharge_pence": 0,
            "bike": "any",
        },
        "parcel": {
            "label": "Parcel, up to a shoebox crate",
            "max_kg": 15,
            "included_kg": 5,
            "surcharge_pence": 150,
            "bike": "any",
        },
        "crate": {
            "label": "Crate or catering order",
            "max_kg": 60,
            "included_kg": 25,
            "surcharge_pence": 450,
            "bike": "trike",
        },
        "bulky": {
            "label": "Bulky load (trike with trailer)",
            "max_kg": 120,
            "included_kg": 60,
            "surcharge_pence": 900,
            "bike": "trike",
        },
    },
    "speeds": {
        "scheduled": {"label": "Scheduled two-hour slot", "percent": 100, "flat_pence": 0},
        "same_day": {"label": "Same day, next free slot", "percent": 115, "flat_pence": 0},
        "express": {"label": "Express, within 90 minutes", "percent": 160, "flat_pence": 300},
    },
}


def round_div(numerator: int, denominator: int) -> int:
    """Round half up for non-negative integers (Python's round() rounds half to even)."""
    return (2 * numerator + denominator) // (2 * denominator)


def ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


@dataclass(frozen=True, slots=True)
class Price:
    base_pence: int
    distance_pence: int
    climb_pence: int
    size_pence: int
    weight_pence: int
    speed_pence: int
    subtotal_pence: int
    vat_pence: int
    total_pence: int
    rider_pay_pence: int
    co2e_saved_g: int

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


def validate_parcel(size: str, kg: int, speed: str) -> dict[str, Any]:
    sizes = TARIFF["sizes"]
    if size not in sizes:
        raise InvalidParcel(f"unknown size '{size}'; choose one of {', '.join(sizes)}")
    if speed not in TARIFF["speeds"]:
        raise InvalidParcel(f"unknown speed '{speed}'")
    spec = sizes[size]
    if not isinstance(kg, int) or isinstance(kg, bool) or kg < 1:
        raise InvalidParcel("weight must be a whole number of kilograms, at least 1")
    if kg > spec["max_kg"]:
        raise InvalidParcel(f"a {size} can weigh at most {spec['max_kg']} kg")
    return spec


def price_for(distance_m: int, climb_m: int, size: str, kg: int, speed: str) -> Price:
    spec = validate_parcel(size, kg, speed)
    t = TARIFF
    distance_pence = ceil_div(distance_m, 100) * t["per_100m_pence"]
    climb_pence = climb_m * t["per_climb_m_pence"]
    size_pence = spec["surcharge_pence"]
    weight_pence = max(0, kg - spec["included_kg"]) * t["per_extra_kg_pence"]
    before_speed = t["base_pence"] + distance_pence + climb_pence + size_pence + weight_pence
    rule = t["speeds"][speed]
    speed_pence = round_div(before_speed * (rule["percent"] - 100), 100) + rule["flat_pence"]
    subtotal = before_speed + speed_pence
    vat = round_div(subtotal * t["vat_percent"], 100)
    return Price(
        base_pence=t["base_pence"],
        distance_pence=distance_pence,
        climb_pence=climb_pence,
        size_pence=size_pence,
        weight_pence=weight_pence,
        speed_pence=speed_pence,
        subtotal_pence=subtotal,
        vat_pence=vat,
        total_pence=subtotal + vat,
        rider_pay_pence=round_div(subtotal * t["rider_share_percent"], 100),
        co2e_saved_g=round_div(distance_m * t["van_g_co2e_per_km"], 1000),
    )


@dataclass(frozen=True, slots=True)
class Quote:
    pickup: str
    dropoff: str
    size: str
    kg: int
    speed: str
    route: Route
    shortest: Route
    price: Price

    @property
    def bike(self) -> str:
        return TARIFF["sizes"][self.size]["bike"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "pickup": self.pickup,
            "dropoff": self.dropoff,
            "size": self.size,
            "kg": self.kg,
            "speed": self.speed,
            "bike": self.bike,
            "route": self.route.to_dict(),
            "shortest": {
                "distance_m": self.shortest.distance_m,
                "climb_m": self.shortest.climb_m,
                "streets": [leg.street for leg in self.shortest.legs],
            },
            "price": self.price.to_dict(),
        }


def quote(pickup: str, dropoff: str, size: str, kg: int, speed: str) -> Quote:
    validate_parcel(size, kg, speed)
    route = easiest_route(pickup, dropoff)
    shortest = shortest_route(pickup, dropoff)
    price = price_for(route.distance_m, route.climb_m, size, kg, speed)
    return Quote(pickup, dropoff, size, kg, speed, route, shortest, price)

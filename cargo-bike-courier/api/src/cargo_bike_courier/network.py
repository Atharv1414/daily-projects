"""Kelderby's street network and the two route searches.

Kelderby is an invented northern English city on a river, with a castle on a hill and a
ridge of terraces to the east. Couriers care about climbing more than distance: a loaded
cargo trike up a 10% street is slower than twice the distance on the flat. So routes are
chosen by *effort*, where one metre of climb counts as ``CLIMB_WEIGHT`` metres of flat
riding, and the shortest-distance route is computed too so the site can show the trade.

Edges are directed: climbing is only charged uphill, so A->B and B->A differ.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from functools import cache

from .errors import NoRoute, UnknownPlace

METRES_PER_UNIT = 4.2  # map units are SVG coordinates in a 1000 x 700 viewBox
CLIMB_WEIGHT = 12  # one metre up costs as much effort as 12 m on the flat
COBBLE_FACTOR = 1.15  # setts shake the load: ride them as if 15% longer


@dataclass(frozen=True, slots=True)
class Place:
    id: str
    name: str
    x: int
    y: int
    elevation_m: int


@dataclass(frozen=True, slots=True)
class Street:
    a: str
    b: str
    name: str
    surface: str = "tarmac"  # tarmac | cobbles | cycleway | steps
    bend: float = 1.0  # real length / straight-line length
    via_elevation_m: int | None = None  # a hump or dip halfway along

    @property
    def rideable(self) -> bool:
        return self.surface != "steps"


PLACES: tuple[Place, ...] = (
    Place("quay", "Kelder Quay", 180, 560, 4),
    Place("canal", "Canal Basin", 110, 420, 6),
    Place("mills", "Weaver's Mills", 250, 380, 22),
    Place("station", "Station Square", 380, 470, 18),
    Place("docks", "Netherby Docks", 560, 615, 3),
    Place("market", "Corn Market", 480, 375, 31),
    Place("castle", "Castle Hill", 410, 215, 96),
    Place("grange", "Hollin Grange", 250, 110, 88),
    Place("uni", "University Quarter", 585, 195, 74),
    Place("infirmary", "Royal Infirmary", 650, 310, 58),
    Place("brewery", "Old Brewery Yard", 700, 470, 26),
    Place("retail", "Riverside Retail Park", 840, 600, 9),
    Place("park", "Ridge Park", 800, 165, 121),
    Place("heights", "Ashby Heights", 905, 300, 133),
)

STREETS: tuple[Street, ...] = (
    Street("quay", "canal", "Towpath", "cycleway", 1.1),
    Street("quay", "station", "Water Lane", "tarmac", 1.05),
    Street("quay", "docks", "Riverside Path", "cycleway", 1.15),
    Street("canal", "mills", "Loom Street", "cobbles", 1.05),
    Street("mills", "station", "Bridge Street", "tarmac", 1.1),
    Street("mills", "market", "Draper Row", "tarmac", 1.05, 36),
    Street("station", "market", "Kirkgate", "tarmac", 1.05),
    Street("station", "docks", "Netherby Road", "tarmac", 1.1),
    Street("station", "castle", "Castle Steps", "steps", 1.0),
    Street("market", "castle", "Castle Wynd", "cobbles", 1.15),
    Street("market", "infirmary", "Infirmary Street", "tarmac", 1.1),
    Street("market", "brewery", "Malt Street", "tarmac", 1.1, 38),
    Street("mills", "grange", "Hollin Lane", "tarmac", 1.35, 54),
    Street("castle", "grange", "Keep Road", "tarmac", 1.1, 101),
    Street("castle", "uni", "College Walk", "cycleway", 1.05),
    Street("uni", "infirmary", "Chancellor's Way", "tarmac", 1.1),
    Street("uni", "park", "Ridge Road", "tarmac", 1.15),
    Street("infirmary", "park", "Gallows Brow", "tarmac", 1.05),
    Street("infirmary", "brewery", "Hop Lane", "tarmac", 1.05),
    Street("brewery", "docks", "Wharf Road", "tarmac", 1.1),
    Street("brewery", "retail", "Ings Lane", "tarmac", 1.1),
    Street("brewery", "heights", "Long Brow", "tarmac", 1.05),
    Street("docks", "retail", "River Cycleway", "cycleway", 1.1),
    Street("retail", "heights", "Switchback Road", "tarmac", 1.45, 70),
    # Short cuts over the hills: what a van satnav picks and a loaded trike avoids.
    Street("station", "brewery", "Kirk Brow", "tarmac", 1.0, 74),
    Street("mills", "castle", "Chapel Bank", "cobbles", 1.0),
    Street("quay", "mills", "Tannery Hill", "tarmac", 1.0, 47),
    Street("docks", "infirmary", "Gallowgate", "tarmac", 1.0, 71),
    Street("grange", "uni", "Moor Edge", "tarmac", 1.05, 118),
    Street("park", "heights", "Terrace Road", "tarmac", 1.1),
)

PLACE_BY_ID: dict[str, Place] = {p.id: p for p in PLACES}


@dataclass(frozen=True, slots=True)
class Leg:
    """One directed traversal of a street."""

    street: str
    start: str
    end: str
    length_m: int
    climb_m: int
    descent_m: int
    surface: str
    elevations: tuple[int, ...]  # start, optional hump, end

    @property
    def effort(self) -> float:
        factor = COBBLE_FACTOR if self.surface == "cobbles" else 1.0
        return self.length_m * factor + CLIMB_WEIGHT * self.climb_m


@dataclass(frozen=True, slots=True)
class Route:
    places: tuple[str, ...]
    legs: tuple[Leg, ...]

    @property
    def distance_m(self) -> int:
        return sum(leg.length_m for leg in self.legs)

    @property
    def climb_m(self) -> int:
        return sum(leg.climb_m for leg in self.legs)

    @property
    def descent_m(self) -> int:
        return sum(leg.descent_m for leg in self.legs)

    @property
    def effort(self) -> float:
        return sum(leg.effort for leg in self.legs)

    def profile(self) -> list[tuple[int, int]]:
        """(distance along the route in metres, elevation in metres) points."""
        points = [(0, PLACE_BY_ID[self.places[0]].elevation_m)]
        travelled = 0
        for leg in self.legs:
            if len(leg.elevations) == 3:
                points.append((travelled + leg.length_m // 2, leg.elevations[1]))
            travelled += leg.length_m
            points.append((travelled, leg.elevations[-1]))
        return points

    def to_dict(self) -> dict[str, object]:
        return {
            "places": list(self.places),
            "streets": [leg.street for leg in self.legs],
            "distance_m": self.distance_m,
            "climb_m": self.climb_m,
            "descent_m": self.descent_m,
            "profile": [list(p) for p in self.profile()],
        }


def straight_length(a: Place, b: Place) -> float:
    return math.hypot(a.x - b.x, a.y - b.y) * METRES_PER_UNIT


def _leg(street: Street, start: str, end: str) -> Leg:
    a, b = PLACE_BY_ID[start], PLACE_BY_ID[end]
    length = int(round(straight_length(a, b) * street.bend / 10.0)) * 10
    elevations = (
        (a.elevation_m, b.elevation_m)
        if street.via_elevation_m is None
        else (a.elevation_m, street.via_elevation_m, b.elevation_m)
    )
    climb = sum(max(0, hi - lo) for lo, hi in zip(elevations, elevations[1:], strict=False))
    descent = sum(max(0, lo - hi) for lo, hi in zip(elevations, elevations[1:], strict=False))
    return Leg(street.name, start, end, length, climb, descent, street.surface, elevations)


@cache
def adjacency() -> dict[str, tuple[Leg, ...]]:
    graph: dict[str, list[Leg]] = {p.id: [] for p in PLACES}
    for street in STREETS:
        if not street.rideable:
            continue
        graph[street.a].append(_leg(street, street.a, street.b))
        graph[street.b].append(_leg(street, street.b, street.a))
    return {k: tuple(v) for k, v in graph.items()}


def _search(origin: str, destination: str, weight: str) -> Route:
    for place in (origin, destination):
        if place not in PLACE_BY_ID:
            raise UnknownPlace(place)
    if origin == destination:
        raise NoRoute("pickup and drop-off are the same place")
    graph = adjacency()
    best: dict[str, float] = {origin: 0.0}
    came_from: dict[str, Leg] = {}
    # (cost, tie-break name, place): the name keeps equal-cost results deterministic.
    heap: list[tuple[float, str, str]] = [(0.0, origin, origin)]
    while heap:
        cost, _, place = heapq.heappop(heap)
        if place == destination:
            break
        if cost > best.get(place, math.inf):
            continue
        for leg in graph[place]:
            step = leg.effort if weight == "effort" else float(leg.length_m)
            candidate = cost + step
            if candidate < best.get(leg.end, math.inf):
                best[leg.end] = candidate
                came_from[leg.end] = leg
                heapq.heappush(heap, (candidate, leg.end, leg.end))
    if destination not in came_from:
        raise NoRoute(f"no rideable route from {origin} to {destination}")
    legs: list[Leg] = []
    place = destination
    while place != origin:
        leg = came_from[place]
        legs.append(leg)
        place = leg.start
    legs.reverse()
    return Route(tuple([origin, *[leg.end for leg in legs]]), tuple(legs))


def easiest_route(origin: str, destination: str) -> Route:
    """The route a courier actually rides: least effort."""
    return _search(origin, destination, "effort")


def shortest_route(origin: str, destination: str) -> Route:
    """The route a van satnav would pick: least distance."""
    return _search(origin, destination, "distance")


def network_dict() -> dict[str, object]:
    return {
        "climb_weight": CLIMB_WEIGHT,
        "cobble_factor": COBBLE_FACTOR,
        "metres_per_unit": METRES_PER_UNIT,
        "places": [
            {"id": p.id, "name": p.name, "x": p.x, "y": p.y, "elevation_m": p.elevation_m}
            for p in PLACES
        ],
        "streets": [
            {
                "a": s.a,
                "b": s.b,
                "name": s.name,
                "surface": s.surface,
                "bend": s.bend,
                "via_elevation_m": s.via_elevation_m,
            }
            for s in STREETS
        ],
    }

"""Three ways to sell a car deck, tried on the same queue of customers."""

from __future__ import annotations

import random
import statistics
import time

from . import ship
from .packing import Item, Packing, _place_one_by_one, pack
from .seed import random_item

DECK = sum(lane.length for lane in ship.LANES)


def _by_metres(items: list[Item], share: float) -> bool:
    """Counts metres sold on each leg and never looks at the lanes."""
    return all(sum(i.space for i in items if leg in i.legs) <= DECK * share for leg in range(2))


def measure(sailings: int = 300, asking: int = 45, seed: int = 11) -> dict[str, dict]:
    """Every sailing gets more customers than it can hold, one after another."""
    rng = random.Random(seed)
    queues = [[random_item(rng, f"{s}-{n}")[0] for n in range(asking)] for s in range(sailings)]
    out: dict[str, dict] = {}

    for name, share in (("count metres", 1.0), ("count metres, keep 15% back", 0.85)):
        sold: list[list[Item]] = []
        for queue in queues:
            items: list[Item] = []
            for item in queue:
                if _by_metres([*items, item], share):
                    items.append(item)
            sold.append(items)
        broken = sum(pack(ship.LANES, items).status == "full" for items in sold)
        out[name] = _summary(sold) | {"cannot_load_percent": 100 * broken / sailings}

    sold = []
    for queue in queues:
        items, lanes = [], {}
        for item in queue:
            places = _place_one_by_one(ship.LANES, [*items, item], lanes)
            if places:
                items.append(item)
                lanes = places
        sold.append(items)
    out["give each booking a fixed lane"] = _summary(sold) | {"cannot_load_percent": 0.0}

    sold, times, statuses = [], [], []
    for queue in queues:
        items, lanes = [], {}
        for item in queue:
            started = time.perf_counter()
            answer: Packing = pack(ship.LANES, [*items, item], lanes)
            times.append((time.perf_counter() - started) * 1000)
            statuses.append(answer.status)
            if answer.fits:
                items.append(item)
                lanes = answer.lanes
        sold.append(items)
    times.sort()
    out["pack again for every booking"] = _summary(sold) | {
        "cannot_load_percent": 0.0,
        "median_ms": statistics.median(times),
        "p99_ms": times[int(len(times) * 0.99)],
        "slowest_ms": times[-1],
        "unsure": statuses.count("unsure"),
        "answers": len(statuses),
    }
    return out


def _summary(sold: list[list[Item]]) -> dict[str, float]:
    metres = [sum(i.length * len(i.legs) for i in items) / 100 for items in sold]
    fares = [sum(ship.fare_pence(len(i.legs), 2, i.length) for i in items) for items in sold]
    return {
        "vehicles": statistics.mean(len(items) for items in sold),
        "metres_carried": statistics.mean(metres),
        "fares_pounds": statistics.mean(fares) / 100,
    }

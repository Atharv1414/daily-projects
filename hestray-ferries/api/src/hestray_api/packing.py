"""Does this set of vehicles fit on the deck?

The ship has one ramp. Whoever drives on first is deepest and leaves last, so vehicles for the
last port go in first and vehicles for the middle port stand between them and the ramp. When those
drive off, vehicles joining at the middle port use the space they leave.

With two legs, that loading order always works as long as every lane is long enough on each leg.
Choosing the lanes is then bin packing with two sizes at once: a through vehicle takes the same
lane on both legs, the others on one only. That is a hard problem in general and an easy one for
four lanes and thirty vehicles. Three steps, each only if the one before found nothing:

1. leave everybody where they are, or deal them out again biggest first;
2. swap vehicles between lanes until nothing sticks out (finds tight fits, proves nothing);
3. search every arrangement (proves that nothing fits, unless it runs out of steps).
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from .ship import GAP, Lane

LEGS = 2
NODE_LIMIT = 4_000
SWAP_ROUNDS = 1_200


@dataclass(frozen=True)
class Item:
    key: str
    length: int
    height: int
    board: int
    alight: int

    @property
    def legs(self) -> range:
        return range(self.board, self.alight)

    @property
    def space(self) -> int:
        return self.length + GAP


@dataclass(frozen=True)
class Packing:
    status: Literal["fits", "full", "unsure"]
    lanes: dict[str, int] = field(default_factory=dict)
    nodes: int = 0

    @property
    def fits(self) -> bool:
        return self.status == "fits"


Loads = list[list[int]]


def _room(lane: Lane, load: Sequence[int], item: Item) -> bool:
    return item.height <= lane.height and all(
        load[leg] + item.space <= lane.length for leg in item.legs
    )


def _add(load: list[int], item: Item, sign: int = 1) -> None:
    for leg in item.legs:
        load[leg] += sign * item.space


def _tightest(lanes: Sequence[Lane], loads: Loads, item: Item) -> int | None:
    """The lane with the least room to spare, keeping the high lanes for those who need them."""
    options = [i for i, lane in enumerate(lanes) if _room(lane, loads[i], item)]
    if not options:
        return None
    return min(
        options,
        key=lambda i: (lanes[i].height, lanes[i].length - max(loads[i][leg] for leg in item.legs)),
    )


def _place_one_by_one(
    lanes: Sequence[Lane], items: Iterable[Item], kept: Mapping[str, int] | None = None
) -> dict[str, int] | None:
    loads: Loads = [[0] * LEGS for _ in lanes]
    places: dict[str, int] = {}
    numbers = [lane.number for lane in lanes]
    for item in items:
        if kept and item.key in kept:
            at = numbers.index(kept[item.key])
            if not _room(lanes[at], loads[at], item):
                return None
        else:
            found = _tightest(lanes, loads, item)
            if found is None:
                return None
            at = found
        _add(loads[at], item)
        places[item.key] = lanes[at].number
    return places


def _swap_until_it_fits(
    lanes: Sequence[Lane], items: Sequence[Item], rounds: int
) -> dict[str, int] | None:
    """Starts with an arrangement that sticks out over the ramp, then repeatedly takes a vehicle
    from a lane that is too full and makes the move or swap that helps most."""
    chance = random.Random(len(items))  # the same question always gets the same answer
    loads: Loads = [[0] * LEGS for _ in lanes]
    at: list[int] = []

    def over(n: int, *changes: tuple[Item, int]) -> int:
        total = 0
        for leg in range(LEGS):
            load = loads[n][leg] - lanes[n].length
            for item, sign in changes:
                if item.board <= leg < item.alight:
                    load += sign * item.space
            total += max(0, load)
        return total

    for item in items:
        options = [n for n, lane in enumerate(lanes) if item.height <= lane.height]
        if not options:
            return None
        best = min(options, key=lambda n: (over(n, (item, 1)), lanes[n].height, n))
        at.append(best)
        _add(loads[best], item)

    for _ in range(rounds):
        full = [n for n in range(len(lanes)) if over(n)]
        if not full:
            return {item.key: lanes[n].number for item, n in zip(items, at, strict=True)}
        i = chance.choice([k for k, n in enumerate(at) if n in full])
        mine, here = items[i], at[i]
        moves: list[tuple[int, float, int, int | None]] = []
        for n, lane in enumerate(lanes):
            if n != here and mine.height <= lane.height:
                change = over(here, (mine, -1)) - over(here) + over(n, (mine, 1)) - over(n)
                moves.append((change, chance.random(), n, None))
        for j, other in enumerate(items):
            there = at[j]
            if there == here or mine.height > lanes[there].height:
                continue
            if other.height <= lanes[here].height:
                change = over(here, (mine, -1), (other, 1)) - over(here)
                change += over(there, (other, -1), (mine, 1)) - over(there)
                moves.append((change, chance.random(), there, j))
        if not moves:
            continue
        # Nearly always the best move, now and then any other, so it can't circle for ever.
        _, _, there, swapped = min(moves) if chance.random() < 0.9 else chance.choice(moves)
        _add(loads[here], mine, -1)
        _add(loads[there], mine)
        at[i] = there
        if swapped is not None:
            _add(loads[there], items[swapped], -1)
            _add(loads[here], items[swapped])
            at[swapped] = here
    return None


def _too_much(lanes: Sequence[Lane], items: Sequence[Item]) -> bool:
    """Obviously impossible: more metres than deck, for everybody or for the tall ones."""
    for height in {0, min(lane.height for lane in lanes)}:
        high = sum(lane.length for lane in lanes if lane.height > height)
        for leg in range(LEGS):
            if sum(i.space for i in items if leg in i.legs and i.height > height) > high:
                return True
    return False


def _search(lanes: Sequence[Lane], items: Sequence[Item], limit: int) -> Packing:
    """Depth first, biggest first. Proves that nothing fits, or finds something that does."""
    loads: Loads = [[0] * LEGS for _ in lanes]
    chosen: list[int] = []
    dead: set[tuple[int, tuple[tuple[int, ...], ...]]] = set()
    lowest = min(lane.height for lane in lanes)
    nodes = 0

    # Space still needed from item i onwards, on each leg: by everything, and by tall vehicles.
    needed = [[[0] * LEGS, [0] * LEGS] for _ in range(len(items) + 1)]
    for i in range(len(items) - 1, -1, -1):
        for kind in (0, 1):
            needed[i][kind] = list(needed[i + 1][kind])
            if kind == 0 or items[i].height > lowest:
                _add(needed[i][kind], items[i])

    def hopeless(i: int) -> bool:
        for leg in range(LEGS):
            free = [lane.length - loads[n][leg] for n, lane in enumerate(lanes)]
            high = sum(f for f, lane in zip(free, lanes, strict=True) if lane.height > lowest)
            if needed[i][0][leg] > sum(free) or needed[i][1][leg] > high:
                return True
        return False

    def same(a: Item, b: Item) -> bool:
        return (a.length, a.height, a.board, a.alight) == (b.length, b.height, b.board, b.alight)

    def go(i: int) -> bool | None:
        nonlocal nodes
        if i == len(items):
            return True
        state = (i, tuple(tuple(load) for load in loads))
        if state in dead or hopeless(i):
            return False
        nodes += 1
        if nodes > limit:
            return None
        # Two identical vehicles swapped over is not a new arrangement.
        first = chosen[-1] if i and same(items[i], items[i - 1]) else 0
        for n in range(first, len(lanes)):
            if not _room(lanes[n], loads[n], items[i]):
                continue
            _add(loads[n], items[i])
            chosen.append(n)
            result = go(i + 1)
            if result is not False:
                return result
            chosen.pop()
            _add(loads[n], items[i], -1)
        if first == 0:
            dead.add(state)
        return False

    result = go(0)
    if result is None:
        return Packing("unsure", nodes=nodes)
    if not result:
        return Packing("full", nodes=nodes)
    places = {item.key: lanes[n].number for item, n in zip(items, chosen, strict=True)}
    return Packing("fits", places, nodes)


def pack(
    lanes: Sequence[Lane],
    items: Sequence[Item],
    current: Mapping[str, int] | None = None,
    limit: int = NODE_LIMIT,
) -> Packing:
    """Finds a lane for everyone, leaving booked vehicles where they are if that works. If not,
    they may all change lanes: nobody has driven on yet, so that costs nothing."""
    if current:
        booked = [i for i in items if i.key in current]
        fresh = [i for i in items if i.key not in current]
        places = _place_one_by_one(lanes, [*booked, *fresh], current)
        if places is not None:
            return Packing("fits", places)
    lowest = min(lane.height for lane in lanes)
    order = sorted(
        items, key=lambda i: (i.height <= lowest, -i.space * len(i.legs), -i.space, i.board, i.key)
    )
    places = _place_one_by_one(lanes, order)
    if places is not None:
        return Packing("fits", places)
    if _too_much(lanes, order):
        return Packing("full")
    places = _swap_until_it_fits(lanes, order, SWAP_ROUNDS)
    if places is not None:
        return Packing("fits", places)
    return _search(lanes, order, limit)


@dataclass(frozen=True)
class Spot:
    key: str
    lane: int
    start: int  # from the closed end of the deck
    length: int


def positions(items: Iterable[Item], lanes: Mapping[str, int], leg: int) -> list[Spot]:
    """Where everybody stands on one leg, deepest first."""
    aboard = [i for i in items if i.board <= leg < i.alight and i.key in lanes]
    aboard.sort(key=lambda i: (lanes[i.key], -i.alight, i.board, i.key))
    spots: list[Spot] = []
    used: dict[int, int] = {}
    for item in aboard:
        lane = lanes[item.key]
        spots.append(Spot(item.key, lane, used.get(lane, 0), item.length))
        used[lane] = used.get(lane, 0) + item.space
    return spots

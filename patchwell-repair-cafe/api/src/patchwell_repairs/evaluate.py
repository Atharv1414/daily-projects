"""Do the two clever bits earn their keep? Both are measured against the obvious alternative."""

from __future__ import annotations

import random
from math import log

from .catalogue import ITEMS
from .odds import shrink
from .seed import REPAIRERS, STARTS, TEAMS, ledger_entries

Bench = tuple[str, str]  # repairer, start


def _demand(rng: random.Random, visitors: int) -> list[tuple[str, str | None]]:
    """(skill, wanted time) in the order people book. A third don't mind when."""
    items = rng.choices(ITEMS, [0.21, 0.13, 0.17, 0.09, 0.14, 0.26], k=visitors)
    return [(i.skill, rng.choice(STARTS) if rng.random() < 0.67 else None) for i in items]


def _first_on_the_list(bench: Bench) -> tuple:
    return (bench[1], bench[0])


def _least_flexible(bench: Bench) -> tuple:
    return (len(REPAIRERS[bench[0]]), bench[1], bench[0])


def _allocate(demand: list, team: tuple[str, ...], order) -> int:
    free = {(name, start) for name in team for start in STARTS}
    served = 0
    for skill, wanted in demand:
        fits = [b for b in free if skill in REPAIRERS[b[0]] and (wanted is None or b[1] == wanted)]
        if fits:
            free.remove(min(fits, key=order))
            served += 1
    return served


def best_possible(demand: list, team: tuple[str, ...]) -> int:
    """The most anyone could serve knowing every booking in advance (bipartite matching)."""
    benches = [(name, start) for name in team for start in STARTS]
    taken: dict[Bench, int] = {}

    def place(i: int, seen: set[Bench]) -> bool:
        skill, wanted = demand[i]
        for b in benches:
            if b in seen or skill not in REPAIRERS[b[0]] or (wanted and b[1] != wanted):
                continue
            seen.add(b)
            if b not in taken or place(taken[b], seen):
                taken[b] = i
                return True
        return False

    return sum(place(i, set()) for i in range(len(demand)))


def compare_allocation(visitors: int, runs: int = 600, seed: int = 11) -> dict[str, float]:
    """Average people served per session under each rule."""
    rng = random.Random(seed)
    totals = {"first": 0, "least_flexible": 0, "best": 0}
    for run in range(runs):
        team = TEAMS[run % len(TEAMS)]
        demand = _demand(rng, visitors)
        totals["first"] += _allocate(demand, team, _first_on_the_list)
        totals["least_flexible"] += _allocate(demand, team, _least_flexible)
        totals["best"] += best_possible(demand, team)
    return {name: total / runs for name, total in totals.items()}


def compare_odds(train_sessions: int, seeds: int = 40) -> dict[str, float]:
    """Log loss on later repairs, lower is better. Raw rates are clipped to 1% and 99%."""
    from datetime import date

    losses = {"item rate": 0.0, "raw part rate": 0.0, "shrunk part rate": 0.0}
    count = 0
    for seed in range(seeds):
        entries = ledger_entries(date(2027, 1, 9), sessions=train_sessions + 20, seed=seed)
        cut = sorted({e["date"] for e in entries})[train_sessions]
        tally: dict[tuple, list[int]] = {}
        for e in entries:
            if e["date"] < cut:
                for key in ((e["item"],), (e["item"], e["part"])):
                    record = tally.setdefault(key, [0, 0])
                    record[0] += e["outcome"] == "fixed"
                    record[1] += 1
        for e in entries:
            if e["date"] < cut:
                continue
            fixed, tried = tally.get((e["item"],), (0, 0))
            item_rate = (fixed + 1) / (tried + 2)
            part_fixed, part_tried = tally.get((e["item"], e["part"]), (0, 0))
            guesses = {
                "item rate": item_rate,
                "raw part rate": part_fixed / part_tried if part_tried else item_rate,
                "shrunk part rate": shrink(part_fixed, part_tried, item_rate),
            }
            for name, p in guesses.items():
                p = min(0.99, max(0.01, p))
                losses[name] -= log(p if e["outcome"] == "fixed" else 1 - p)
            count += 1
    return {name: loss / count for name, loss in losses.items()}

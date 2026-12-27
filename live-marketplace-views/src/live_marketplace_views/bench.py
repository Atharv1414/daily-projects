"""How long it takes to bring the views up to date: by applying a change, or from the beginning."""

from __future__ import annotations

import statistics
import time
from collections.abc import Iterable
from itertools import islice
from typing import Any

from live_marketplace_views.circuit import Circuit
from live_marketplace_views.generator import EventStream, Scale
from live_marketplace_views.marketplace import TABLES, marketplace_views
from live_marketplace_views.oracle import Oracle
from live_marketplace_views.tables import KeyedTable, parse_event
from live_marketplace_views.zset import ZSet


def _digest(events: Iterable[dict[str, Any]], tables: dict[str, KeyedTable]) -> dict[str, ZSet]:
    deltas = {name: ZSet() for name in tables}
    for raw in events:
        event = parse_event(raw, TABLES)
        tables[event.table].apply(event, deltas[event.table])
    return deltas


def _valid(events: Iterable[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    return (e for e in events if not isinstance(e["row"].get("unit_pence"), str))


def benchmark(lines: int, largest_batch: int = 50_000) -> None:
    stream = EventStream(Scale(lines))
    trade = iter(_valid(stream.trade()))
    later = 2 * largest_batch
    history = [*stream.catalogue(), *islice(trade, int(lines * 2.05) - later)]
    tables = {name: KeyedTable() for name in TABLES}
    views = marketplace_views()
    circuit = Circuit(views)

    started = time.perf_counter()
    circuit.step(_digest(history, tables))
    loaded = time.perf_counter() - started
    remembered = sum(node.remembered for node in circuit.stats())
    print(f"{len(history):,} events in the past, taken in at once in {loaded:.1f} s")
    print(f"{remembered:,} rows remembered by {len(circuit.stats())} operators\n")

    oracle = Oracle(TABLES, tables)
    times = []
    for _ in range(5):
        started = time.perf_counter()
        for plan in views.values():
            oracle.calculate(plan)
        times.append(time.perf_counter() - started)
    scratch = statistics.median(times)
    print(f"DuckDB, all {len(views)} views from the beginning: {scratch * 1000:,.0f} ms\n")

    print(f"{'change':<34}{'time':>12}{'lines changed':>16}{'against DuckDB':>18}")
    size = 1
    while size <= largest_batch:
        repeats = 20 if size <= 1000 else 1
        _measure(f"{size:,} new events", circuit, tables, trade, size, repeats, scratch)
        size *= 10
    _measure("1 listing changes category", circuit, tables, stream.corrections(20), 1, 20, scratch)
    seller = stream.event("sellers", stream.seller(1, commission_bp=900))
    _measure("largest seller, new commission", circuit, tables, iter([seller]), 1, 1, scratch)


def _measure(
    label: str,
    circuit: Circuit,
    tables: dict[str, KeyedTable],
    events: Iterable[dict[str, Any]],
    size: int,
    repeats: int,
    scratch: float,
) -> None:
    source = iter(events)
    times, changed = [], []
    for _ in range(repeats):
        batch = list(islice(source, size))
        if len(batch) < size:
            break
        started = time.perf_counter()
        changes = circuit.step(_digest(batch, tables))
        times.append(time.perf_counter() - started)
        changed.append(sum(len(delta) for delta in changes.values()))
    if not times:
        return
    seconds = statistics.median(times)
    ratio = scratch / seconds
    verdict = f"{ratio:,.0f}x faster" if ratio >= 1.5 else f"{1 / ratio:,.1f}x its time"
    milliseconds = f"{seconds * 1000:,.2f} ms"
    print(f"{label:<34}{milliseconds:>12}{statistics.median(changed):>16,.0f}{verdict:>18}")

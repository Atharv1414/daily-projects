"""Command line: a demonstration, a benchmark, and the engine on a file of events."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Iterable, Sequence
from itertools import islice
from pathlib import Path

from live_marketplace_views.bench import benchmark
from live_marketplace_views.engine import Engine
from live_marketplace_views.errors import LiveViewsError
from live_marketplace_views.generator import EventStream, Scale
from live_marketplace_views.marketplace import TABLES, marketplace_views
from live_marketplace_views.oracle import Oracle
from live_marketplace_views.store import Store
from live_marketplace_views.zset import Row


class PowerCut(Exception):
    """Raised on purpose, between writing a batch and committing it."""


def _table(columns: Sequence[str], rows: Iterable[Row], limit: int = 8) -> None:
    lines = [[_cell(c, v) for c, v in zip(columns, row, strict=True)] for row in rows][:limit]
    widths = [max(len(c), *(len(line[i]) for line in lines)) for i, c in enumerate(columns)]
    print("  " + "  ".join(c.ljust(w) for c, w in zip(columns, widths, strict=True)))
    for line in lines:
        print("  " + "  ".join(v.ljust(w) for v, w in zip(line, widths, strict=True)))


def _cell(column: str, value: object) -> str:
    if isinstance(value, int) and column in ("gross", "refunded", "net", "commission"):
        return f"£{value / 100:,.2f}"
    if isinstance(value, int) and column == "refund_bp":
        return f"{value / 100:.2f}%"
    return "" if value is None else str(value)


def audit(engine: Engine, store: Store) -> bool:
    oracle = Oracle(TABLES, engine.tables)
    agreed = True
    for name, plan in engine.circuit.views.items():
        verdict = oracle.compare(name, plan, store.read_view(name, plan.columns))
        agreed &= verdict.agrees
        result = (
            "same" if verdict.agrees else f"{verdict.missing} missing, {verdict.unexpected} extra"
        )
        print(f"  {name:<24}{verdict.rows:>8,} rows   {result}")
    return agreed


def demo(lines: int) -> int:
    views = marketplace_views()
    stream = EventStream(Scale(lines))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "views.db"
        store = Store(path)
        new, repeated = store.append(stream.catalogue())
        more, again = store.append(stream.trade())
        print(f"Log: {new + more:,} events, {repeated + again:,} sent twice and ignored")

        def pull_the_plug(batch: int) -> None:
            if batch == 25:
                raise PowerCut

        print("\nThe power goes in batch 25, after its changes are written, before they are saved")
        engine = Engine(store, TABLES, views, snapshot_every=10, before_commit=pull_the_plug)
        try:
            engine.run()
        except PowerCut:
            store.close()
        store = Store(path)
        engine = Engine(store, TABLES, views, snapshot_every=10)
        print(f"  back at event {engine.position:,}, {engine.replayed:,} events replayed in memory")
        reports = engine.run()
        print(
            f"  finished: {sum(r.out_of_date for r in reports):,} events were out of date, "
            f"{len(store.rejected())} refused, for example: {store.rejected()[0][1]}"
        )

        print("\nSellers to look at (20 sales or more, 8% or more refunded)")
        columns = views["refund_watchlist"].columns
        watch = sorted(store.read_view("refund_watchlist", columns), key=lambda r: -r[-1])
        _table(columns, watch, 5)

        print("\nOne late refund arrives, for a sale on the first day")
        first = min(row for row in engine.tables["order_lines"].contents() if row[6] == "shipped")
        refund = {"refund_id": 9_000_001, "line_id": first[0], "refund_pence": 100}
        store.append([stream.event("refunds", refund)])
        report = engine.process_batch()
        assert report is not None
        print(f"  {report.view_changes} lines changed in {report.seconds * 1000:.1f} ms")
        for name in views:
            for _, row, weight in store.changes(name, report.batch - 1):
                print(f"  {'+' if weight > 0 else '-'} {name}: {', '.join(map(str, row))}")

        print("\nThe same views, calculated from the beginning by DuckDB")
        agreed = audit(engine, store)
        store.close()
    return 0 if agreed else 1


def run(database: Path, events: Path | None) -> int:
    """Reads events as JSON lines, brings the views up to date, and checks them."""
    store = Store(database)
    if events:
        with events.open(encoding="utf-8") as lines:
            new, repeated = store.append(json.loads(line) for line in lines if line.strip())
        print(f"{new:,} new events, {repeated:,} known already")
    engine = Engine(store, TABLES, marketplace_views())
    for report in engine.run():
        print(
            f"batch {report.batch}: {report.events} events, {report.view_changes} lines changed, "
            f"{report.rejected} refused, {report.seconds * 1000:.0f} ms"
        )
    engine.save_snapshot()
    agreed = audit(engine, store)
    store.close()
    return 0 if agreed else 1


def explain(lines: int) -> int:
    """Shows the shared graph and what each operator does with the last 1,000 events."""
    store = Store(":memory:")
    stream = EventStream(Scale(lines))
    store.append([*stream.catalogue(), *stream.trade()])
    engine = Engine(store, TABLES, marketplace_views())
    engine.run()
    print(f"{'operator':<34}{'views':>6}{'rows in':>11}{'rows out':>11}{'remembers':>11}{'ms':>8}")
    for node in engine.circuit.stats():
        print(
            f"{node.label:<34}{len(node.used_by):>6}{node.rows_in:>11,}{node.rows_out:>11,}"
            f"{node.remembered:>11,}{node.seconds * 1000:>8,.0f}"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="live-views", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, default in (("demo", 20_000), ("bench", 200_000), ("explain", 20_000)):
        command = commands.add_parser(name)
        command.add_argument("--lines", type=int, default=default, help="order lines to invent")
    export = commands.add_parser("generate", help="write invented events as JSON lines")
    export.add_argument("--lines", type=int, default=2_000)
    export.add_argument("--first", type=int, default=None, help="only the first events")
    runner = commands.add_parser("run", help="bring a database up to date and check it")
    runner.add_argument("database", type=Path)
    runner.add_argument("events", type=Path, nargs="?")
    arguments = parser.parse_args(argv)

    try:
        match arguments.command:
            case "demo":
                return demo(arguments.lines)
            case "bench":
                benchmark(arguments.lines, min(50_000, arguments.lines // 4))
                return 0
            case "explain":
                return explain(arguments.lines)
            case "generate":
                stream = EventStream(Scale(arguments.lines))
                for event in islice((*stream.catalogue(), *stream.trade()), arguments.first):
                    print(json.dumps(event))
                return 0
            case _:
                return run(arguments.database, arguments.events)
    except (LiveViewsError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

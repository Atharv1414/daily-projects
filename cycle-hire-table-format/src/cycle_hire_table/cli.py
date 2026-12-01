"""Command-line interface: ``cycle-hire-table <command>``."""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from collections.abc import Sequence

import duckdb

from . import __version__
from .datagen import generate_trips
from .errors import TableError
from .maintenance import compact, expire_snapshots, remove_orphan_files
from .pipeline import START, run_demo, timestamp_label
from .table import Table


def _print_rows(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> None:
    cells = [[str(c) for c in headers]] + [[("" if v is None else str(v)) for v in r] for r in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
    for n, row in enumerate(cells):
        print("  ".join(v.ljust(w) for v, w in zip(row, widths, strict=True)).rstrip())
        if n == 0:
            print("  ".join("-" * w for w in widths))


def cmd_demo(args: argparse.Namespace) -> int:
    report = run_demo(args.workdir, seed=args.seed)
    print(report.render())
    print(f"\nTable left at {args.workdir}/trips - try: cycle-hire-table history {args.workdir}/trips")
    return 0 if report.all_checks_pass else 1


def cmd_init(args: argparse.Namespace) -> int:
    table = Table.create(args.table)
    trips = generate_trips(START, args.days, seed=args.seed).drop_columns(["bike_type"])
    snapshot = table.append(trips)
    print(f"created {args.table} with {snapshot.summary['total_records']:,} trips in snapshot 1")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    rows = [
        (
            timestamp_label(h["timestamp_ms"]),
            h["snapshot_id"],
            h["parent_id"],
            h["operation"],
            f"+{h.get('added_files', 0)}/-{h.get('removed_files', 0)}",
            h.get("total_files", ""),
            f"{h.get('total_records', 0):,}",
            "*" if h["is_current"] else "",
        )
        for h in Table.load(args.table).history()
    ]
    _print_rows(["time", "snapshot", "parent", "operation", "files +/-", "files", "rows", "current"], rows)
    return 0


def cmd_files(args: argparse.Namespace) -> int:
    table = Table.load(args.table)
    by_partition: dict[str, list[int]] = defaultdict(list)
    for f in table.live_files(snapshot_id=args.snapshot):
        by_partition[f.partition].append(f.record_count)
    rows = [(p, len(c), f"{sum(c):,}", min(c), max(c)) for p, c in sorted(by_partition.items())]
    _print_rows([table.metadata.partition_spec.name, "files", "rows", "smallest", "largest"], rows)
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    table = Table.load(args.table)
    plan = table.scan(args.where, snapshot_id=args.snapshot)
    con = duckdb.connect()
    con.register("trips", plan.to_arrow())
    result = con.execute(args.sql)
    assert result.description is not None
    _print_rows([d[0] for d in result.description], result.fetchall())
    print(
        f"\n(snapshot {plan.snapshot.snapshot_id if plan.snapshot else '-'}: read {plan.files_scanned} of "
        f"{plan.total_files} files; {plan.pruned_by_partition} pruned by partition, "
        f"{plan.pruned_by_stats} by stats)"
    )
    return 0


def cmd_compact(args: argparse.Namespace) -> int:
    result = compact(Table.load(args.table))
    print("nothing to compact" if result is None else result)
    return 0


def cmd_expire(args: argparse.Namespace) -> int:
    table = Table.load(args.table)
    print(expire_snapshots(table, retain_last=args.retain_last))
    print(f"orphans removed: {len(remove_orphan_files(table, older_than_s=args.orphan_age))}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    snap = Table.load(args.table).rollback_to(args.snapshot)
    print(f"current snapshot is now {snap.snapshot_id} ({snap.operation})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cycle-hire-table",
        description="An ACID table format on Parquet for cycle-hire trips: snapshots, time travel, "
        "schema evolution, pruning, compaction.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("demo", help="run the 10-step end-to-end scenario with checks")
    p.add_argument("--workdir", default="build/demo")
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("init", help="create a table and load synthetic trips in one snapshot")
    p.add_argument("table")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("history", help="list snapshots, oldest first")
    p.add_argument("table")
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("files", help="data files per partition")
    p.add_argument("table")
    p.add_argument("--snapshot", type=int)
    p.set_defaults(func=cmd_files)

    p = sub.add_parser("query", help="run SQL (DuckDB) over the table, exposed as 'trips'")
    p.add_argument("table")
    p.add_argument("sql")
    p.add_argument("--where", help='pushdown filter, e.g. "started_at >= 2026-11-05 AND member_id = M00042"')
    p.add_argument("--snapshot", type=int, help="time travel to this snapshot id")
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("compact", help="rewrite small files")
    p.add_argument("table")
    p.set_defaults(func=cmd_compact)

    p = sub.add_parser("expire", help="expire old snapshots and remove orphan files")
    p.add_argument("table")
    p.add_argument("--retain-last", type=int, default=5)
    p.add_argument("--orphan-age", type=float, default=3600, help="seconds; younger files are left alone")
    p.set_defaults(func=cmd_expire)

    p = sub.add_parser("rollback", help="make an earlier snapshot current")
    p.add_argument("table")
    p.add_argument("snapshot", type=int)
    p.set_defaults(func=cmd_rollback)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (TableError, duckdb.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

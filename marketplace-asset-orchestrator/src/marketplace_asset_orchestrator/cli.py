"""``tidemark`` command line: generate data, inspect status, plan, materialise, tick, demo."""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

from .demo import format_comparison, run_scenario
from .engine.automation import freshness_report, tick
from .engine.lineage import mermaid
from .pipeline.sources import correct_price_glitch, generate
from .project import Project


def _as_of(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def cmd_generate(args: argparse.Namespace, project: Project) -> int:
    generate(project.landing, date.fromisoformat(args.until), orders_per_day=args.orders_per_day)
    print(f"landed files up to {args.until} in {project.landing}")
    return 0


def cmd_status(args: argparse.Namespace, project: Project) -> int:
    resolver = project.resolver(_as_of(args.as_of))
    print(f"as of {resolver.as_of} (partitions are complete days before this date)")
    print(f"{'asset':<28}{'parts':>6}{'fresh':>7}{'stale':>7}  reasons")
    for name in project.graph.topo_order():
        statuses = [resolver.status(name, k) for k in resolver.keys(name)]
        reasons = Counter(r for s in statuses for r in s.reasons)
        stale = sum(s.stale for s in statuses)
        unavailable = sum(s.unavailable for s in statuses)
        detail = ", ".join(f"{r} {n}" for r, n in reasons.most_common())
        if unavailable:
            detail += f" (unavailable {unavailable})"
        print(f"{name:<28}{len(statuses):>6}{len(statuses) - stale:>7}{stale:>7}  {detail}")
    return 0


def cmd_plan(args: argparse.Namespace, project: Project) -> int:
    plan = project.plan(args.select, args.partitions, args.force, _as_of(args.as_of))
    print(plan.describe(limit=args.limit))
    return 0


def cmd_materialise(args: argparse.Namespace, project: Project) -> int:
    as_of = _as_of(args.as_of)
    plan = project.plan(args.select, args.partitions, args.force, as_of)
    print(plan.describe(limit=10))
    if args.dry_run:
        return 0
    executor = project.executor(as_of, args.workers, args.writers, not args.no_early_cutoff)
    result = executor.run(plan, args.select)
    print(result.summary())
    for r in result.results:
        if r.status in ("failed", "check_failed"):
            print(f"  {r.status}: {r.asset}[{r.partition}] {r.error}")
    return 0 if result.ok else 1


def cmd_tick(args: argparse.Namespace, project: Project) -> int:
    plan, result = tick(
        project.graph,
        project.catalog,
        project.default_as_of(),
        project.resources,
        lookback_days=args.lookback_days,
    )
    print(plan.describe(limit=10))
    print(result.summary())
    return 0 if result.ok else 1


def cmd_freshness(args: argparse.Namespace, project: Project) -> int:
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(UTC)
    violations = freshness_report(
        project.graph, project.catalog, project.default_as_of(), now, project.resources
    )
    for v in violations:
        print(f"LATE {v.asset}[{v.partition}] {v.problem}, due {v.deadline:%Y-%m-%d %H:%M}")
    print(f"{len(violations)} freshness violations")
    return 1 if violations else 0


def cmd_lineage(args: argparse.Namespace, project: Project) -> int:
    print(mermaid(project.graph, project.resolver() if args.status else None))
    return 0


def cmd_correct(args: argparse.Namespace, project: Project) -> int:
    print(f"re-delivered orders file with {correct_price_glitch(project.landing)} prices fixed")
    return 0


def cmd_query(args: argparse.Namespace, project: Project) -> int:
    for row in project.warehouse.rows(args.sql):
        print(" | ".join(str(v) for v in row))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tidemark", description=__doc__)
    parser.add_argument("--root", default="data", help="project directory (default ./data)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("generate", help="land simulated source files up to a date")
    p.add_argument("--until", default="2026-11-30")
    p.add_argument("--orders-per-day", type=int, default=1800)
    p.set_defaults(fn=cmd_generate)

    p = sub.add_parser("status", help="fresh and stale partitions per asset")
    p.add_argument("--as-of")
    p.set_defaults(fn=cmd_status)

    for name, fn in (("plan", cmd_plan), ("materialise", cmd_materialise)):
        p = sub.add_parser(name, help=f"{name} a selection of assets and partitions")
        p.add_argument("--select", default="*", help="'*', 'asset', 'asset+', '+asset', commas")
        p.add_argument("--partitions", help="'2026-11-01..2026-11-30', a list, or '*'")
        p.add_argument("--force", action="store_true", help="rebuild targets even if fresh")
        p.add_argument("--as-of")
        if name == "plan":
            p.add_argument("--limit", type=int, default=40)
        else:
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--workers", type=int, default=4)
            p.add_argument("--writers", type=int, default=1)
            p.add_argument("--no-early-cutoff", action="store_true")
        p.set_defaults(fn=fn)

    p = sub.add_parser("tick", help="materialise whatever is missing or stale recently")
    p.add_argument("--lookback-days", type=int, default=45)
    p.set_defaults(fn=cmd_tick)

    p = sub.add_parser("freshness", help="report assets late against their deadline")
    p.add_argument("--now", help="ISO timestamp, default now")
    p.set_defaults(fn=cmd_freshness)

    p = sub.add_parser("lineage", help="print the asset graph as Mermaid")
    p.add_argument("--status", action="store_true", help="colour by staleness")
    p.set_defaults(fn=cmd_lineage)

    p = sub.add_parser("correct-glitch", help="re-deliver 12 Nov orders with prices fixed")
    p.set_defaults(fn=cmd_correct)

    p = sub.add_parser("query", help="run SQL against the warehouse")
    p.add_argument("sql")
    p.set_defaults(fn=cmd_query)

    p = sub.add_parser("demo", help="run the full scenario with and without early cutoff")
    p.set_defaults(fn=None)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if args.command == "demo":
        root = Path(args.root)
        with_cutoff = run_scenario(root / "demo-cutoff", early_cutoff=True)
        without = run_scenario(root / "demo-no-cutoff", early_cutoff=False)
        print(format_comparison(with_cutoff, without))
        return 0
    project = Project.open(args.root)
    try:
        return args.fn(args, project)
    finally:
        project.close()


if __name__ == "__main__":
    sys.exit(main())

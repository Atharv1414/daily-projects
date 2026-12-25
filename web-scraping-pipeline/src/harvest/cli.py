import argparse
import json
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymysql

from .archive import Archive
from .config import load_config
from .db import AlreadyRunning, Database
from .health import check_sources
from .http import Fetcher
from .pipeline import RunReport, replay_source, run_source
from .quality import CHECKS
from .report import gather, render


def run(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    names = args.source or list(config.sources)
    if unknown := set(names) - set(config.sources):
        raise ValueError(f"unknown source: {', '.join(sorted(unknown))}")
    fetcher = Fetcher(config.http)
    archive = Archive(config.archive) if config.archive and not args.dry_run else None
    return _report(
        args.dry_run,
        lambda db: [run_source(n, config, fetcher, db, archive, args.accept) for n in names],
    )


def replay(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    if args.source not in config.sources:
        raise ValueError(f"unknown source: {args.source}")
    if config.archive is None:
        raise ValueError("no archive is configured")
    archive, name = Archive(config.archive), args.source
    # Oldest first, so that each day is checked against days that are already corrected.
    chosen = archive.find(name, args.crawl)
    crawls = archive.runs(name) if args.all else [chosen]
    return _report(
        args.dry_run,
        lambda db: [replay_source(name, config, archive, c, db, args.accept) for c in crawls],
    )


def _report(dry_run: bool, work: Callable[[Database | None], list[RunReport]]) -> int:
    if dry_run:
        reports = work(None)
    else:
        with Database() as db, db.exclusive():
            reports = work(db)
    for report in reports:
        print(json.dumps(asdict(report)))
    return 2 if any(r.status == "failed" for r in reports) else 0


def status(args: argparse.Namespace) -> int:
    config, max_age = load_config(args.config), timedelta(hours=args.max_age_hours)
    with Database() as db:
        found = check_sources(db, config.sources, datetime.now(UTC), max_age)
    for source in found:
        print(json.dumps(asdict(source)))
    return 0 if all(source.healthy for source in found) else 2


def report(args: argparse.Namespace) -> int:
    config, max_age = load_config(args.config), timedelta(hours=args.max_age_hours)
    with Database() as db:
        page = render(gather(db, list(config.sources), datetime.now(UTC), args.days, max_age))
    unfinished = args.output.with_name(f".{args.output.name}.{os.getpid()}.tmp")
    unfinished.write_text(page, encoding="utf-8")
    unfinished.replace(args.output)  # atomic, so nobody opens half a report
    print(f"wrote {args.output}")
    return 0


def migrate(_args: argparse.Namespace) -> int:
    with Database() as db, db.exclusive():
        print("applied:", ", ".join(db.migrate()) or "nothing to do")
    return 0


def _period(text: str) -> int:
    days = int(text)
    if not 2 <= days <= 90:
        raise argparse.ArgumentTypeError("must be from 2 to 90")
    return days


def _max_age(p: argparse.ArgumentParser) -> None:
    p.add_argument("--max-age-hours", type=float, default=26, help="default: 26, for a daily run")


def _shared(p: argparse.ArgumentParser, dry_run_help: str) -> None:
    p.add_argument("--dry-run", action="store_true", help=dry_run_help)
    p.add_argument(
        "--accept",
        action="append",
        default=[],
        choices=CHECKS,
        help="load even though this check fails; it is recorded as accepted",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harvest")
    parser.add_argument("--config", type=Path, default=Path("config/sources.yaml"))
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("migrate", help="create or update the MySQL schema")
    p.set_defaults(func=migrate)
    p = sub.add_parser("run", help="scrape, clean and load")
    p.add_argument("source", nargs="*", help="default: every configured source")
    p.set_defaults(func=run)
    _shared(p, "crawl and check, but write nothing")
    p = sub.add_parser("replay", help="parse and load an archived crawl again, without the site")
    p.add_argument("source")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--crawl", default="", help="start of the crawl's name; default: latest")
    which.add_argument("--all", action="store_true", help="every archived crawl, oldest first")
    p.set_defaults(func=replay)
    _shared(p, "parse and check, but write nothing")
    p = sub.add_parser("status", help="report freshness; exit code 2 if any source needs attention")
    _max_age(p)
    p.set_defaults(func=status)
    p = sub.add_parser("report", help="write an HTML page of recent crawls and price moves")
    p.add_argument("--days", type=_period, default=30, help="2 to 90; default: 30")
    p.add_argument("--output", type=Path, default=Path("report.html"))
    _max_age(p)
    p.set_defaults(func=report)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )
    try:
        return args.func(args)
    except AlreadyRunning as exc:
        print(f"skipped: {exc}", file=sys.stderr)
        return 0  # the earlier run is still working, which is not an error for cron
    except (ValueError, OSError, pymysql.MySQLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

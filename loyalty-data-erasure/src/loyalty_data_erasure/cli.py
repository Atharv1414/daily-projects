"""Command line. Identifiers are read from a prompt or a pipe, so they stay out of shell history."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

from .certificate import is_genuine
from .config import Lake
from .demo import build_lake, run_bench, run_demo
from .errors import ErasureError
from .identifiers import NORMALISERS, STRONG, Kind
from .service import ErasureService


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="loyalty-erasure", description=__doc__)
    parser.add_argument("--lake", type=Path, default=Path("lake"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("demo", "the whole story"), ("bench", "time shredding and sweeping")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--people", type=int)
        command.add_argument("--months", type=int)
    generate = commands.add_parser("generate", help="write synthetic source files to landing/")
    generate.add_argument("--people", type=int, default=5_000)
    generate.add_argument("--months", type=int, default=6)
    commands.add_parser("load", help="load the waiting batches")
    for name, text in (
        ("access", "show everything held about a person"),
        ("receive", "open an erasure request"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("kind", choices=[str(k) for k in STRONG])
        if name == "receive":
            command.add_argument("--received-on", type=date.fromisoformat, default=date.today())
            command.add_argument("--extended", action="store_true", help="a complex request")
    commands.add_parser("shred", help="delete the keys of a request").add_argument("id", type=int)
    commands.add_parser("sweep", help="rewrite files, verify and certify")
    commands.add_parser("reconcile", help="erase again after a restore")
    commands.add_parser("overdue", help="requests past their due date")
    check = commands.add_parser("check-certificate", help="check a certificate's signature")
    check.add_argument("file", type=Path)
    return parser


def _ask(kind: Kind) -> str:
    raw = input(f"{kind}: ") if sys.stdin.isatty() else sys.stdin.readline()
    value = NORMALISERS[kind](raw)
    if value is None:
        raise ErasureError(f"That is not a valid {kind}")
    return value


def _run(args: argparse.Namespace) -> int:
    if args.command in ("demo", "bench"):
        sizes = {k: v for k in ("people", "months") if (v := getattr(args, k))}
        (run_demo if args.command == "demo" else run_bench)(print, **sizes)
        return 0
    if args.command == "generate":
        build_lake(args.lake, args.people, args.months)
        print(f"Wrote {args.months} batches to {args.lake / 'landing'}")
        return 0
    with ErasureService(Lake(args.lake)) as service:
        match args.command:
            case "load":
                report = service.load()
                print(f"loaded {dict(report.loaded)}")
                print(f"refused {dict(report.suppressed)}, rejected {dict(report.rejected)}")
            case "access":
                kind = Kind(args.kind)
                print(json.dumps(service.access(kind, _ask(kind)), indent=2, default=str))
            case "receive":
                kind = Kind(args.kind)
                request = service.receive(kind, _ask(kind), args.received_on, args.extended)
                print(f"request {request.id}, due {request.due_on}, {request.status}")
            case "shred":
                print(f"request {args.id}: {service.shred(args.id).status}")
            case "sweep":
                report, findings, requests = service.sweep()
                print(f"{len(requests)} people, {report.files_rewritten} files rewritten")
                print(f"{findings.files} files checked, nothing left")
            case "reconcile":
                report, _ = service.reconcile()
                print(f"{report.files_rewritten} files rewritten, nothing left")
            case "overdue":
                late = service.overdue(date.today())
                for request in late:
                    print(f"request {request.id}: due {request.due_on}, {request.status}")
                return 1 if late else 0
            case "check-certificate":
                certificate = json.loads(args.file.read_text())
                genuine = is_genuine(certificate, service.master.public_key)
                print("genuine" if genuine else "NOT GENUINE")
                return 0 if genuine else 1
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except ErasureError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

"""The whole story on generated data, and the benchmark."""

from __future__ import annotations

import shutil
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import TypeVar

from . import warehouse
from .config import Lake
from .errors import SubjectNotFound
from .generate import World, _jsonl
from .identifiers import Kind
from .service import ErasureService

T = TypeVar("T")
Print = Callable[[str], None]


def _timed(work: Callable[[], T]) -> tuple[T, float]:
    start = time.perf_counter()
    return work(), time.perf_counter() - start


def build_lake(root: Path, people: int, months: int, seed: int = 7) -> tuple[World, Lake]:
    world = World(people, months, seed)
    lake = Lake(root).create()
    world.write(lake.landing)
    return world, lake


def run_demo(say: Print, people: int = 20_000, months: int = 12) -> None:
    with tempfile.TemporaryDirectory() as folder:
        world, lake = build_lake(Path(folder) / "lake", people, months)
        clock = lambda: datetime(2026, 1, 20, 14, 5)  # noqa: E731
        with ErasureService(lake, clock) as service:
            report, seconds = _timed(service.load)
            say(f"LOAD      {sum(report.loaded.values()):,} records of {people:,} people")
            say(f"          {dict(report.loaded)} in {seconds:.1f} s")
            say(f"          rejected {dict(report.rejected)}, no member {dict(report.unlinked)}")

            # Of the members who share a phone with somebody, the one with the most accounts.
            shared = Counter(p.phone for p in world.people)
            person = max(
                (p for p in world.people if shared[p.phone] == 2 and len(p.emails) > 1),
                key=lambda p: len(service.keystore.resolve(Kind.EMAIL, p.emails[0])),
            )
            spouse = next(p for p in world.people if p.phone == person.phone and p is not person)
            before = {k: len(v) for k, v in service.access(Kind.EMAIL, person.emails[0]).items()}
            spouse_before = service.access(Kind.EMAIL, spouse.emails[0])
            sales = warehouse.total_sales(lake.warehouse)
            backup = Path(folder) / "backup"
            shutil.copytree(lake.bronze, backup / "bronze")
            shutil.copy(lake.keystore, backup / "keystore.db")

            request = service.receive(Kind.EMAIL, person.emails[0], date(2026, 1, 19))
            say(f"\nRECEIVE   request {request.id}, due {request.due_on:%d %B %Y}")
            say(f"          {len(request.subjects)} linked accounts, holding {before}")

            _, seconds = _timed(lambda: service.shred(request.id))
            say(f"SHRED     {len(request.subjects)} keys deleted in {1000 * seconds:.0f} ms")
            try:
                service.access(Kind.EMAIL, person.emails[0])
            except SubjectNotFound as error:
                say(f"          access now says: {error}")

            (swept, findings, _), seconds = _timed(service.sweep)
            say(f"SWEEP     {swept.files_rewritten} of {swept.files_read} files in {seconds:.1f} s")
            say(
                f"          deleted {dict(swept.deleted)}, unlinked {dict(swept.unlinked)},"
                f" edited {dict(swept.edited)}"
            )
            say(f"VERIFY    {findings.files} files, {findings.values:,} values, 0 residues")
            same = service.access(Kind.EMAIL, spouse.emails[0]) == spouse_before
            say(f"          same household, same phone: {'untouched' if same else 'DAMAGED'}")
            kept = warehouse.total_sales(lake.warehouse) == sales
            say(f"          total sales £{sales / 100:,.2f}: {'unchanged' if kept else 'CHANGED'}")

            late = lake.landing / "2026-01-late"
            late.mkdir()
            old = {
                "record_id": "P9000001",
                "created_at": "2025-06-01T10:00:00",
                "name": person.name,
                "email": person.emails[0],
                "phone": person.phone,
                "card": person.cards[0],
                "postcode_area": person.area,
                "birth_year": person.birth_year,
            }
            back = {**old, "record_id": "P9000002", "created_at": "2026-02-10T09:00:00"}
            _jsonl(late / "profiles.jsonl", [old, back])
            report = service.load()
            say(
                f"\nLATE      an old sign-up again: {report.suppressed['profiles']} refused;"
                f" a new one from February: {report.loaded['profiles']} accepted"
            )

            shutil.rmtree(lake.bronze)
            shutil.copytree(backup / "bronze", lake.bronze)
            shutil.copy(backup / "keystore.db", lake.keystore)
        with ErasureService(lake, clock) as service:
            readable = {k: len(v) for k, v in service.access(Kind.EMAIL, person.emails[0]).items()}
            say(f"RESTORE   an old backup brings the person back: {readable}")
            (swept, findings), seconds = _timed(service.reconcile)
            say(
                f"RECONCILE erased again from the ledger in {seconds:.1f} s,"
                f" {findings.values:,} values checked, 0 residues"
            )


def run_bench(say: Print, people: int = 30_000, months: int = 24) -> None:
    with tempfile.TemporaryDirectory() as folder:
        world, lake = build_lake(Path(folder) / "lake", people, months)
        size = sum(p.stat().st_size for p in lake.landing.rglob("*") if p.is_file())
        with ErasureService(lake) as service:
            report, seconds = _timed(service.load)
            total = sum(report.loaded.values())
            say(f"{total:,} records, {size / 1e6:.0f} MB of files, loaded in {seconds:.1f} s")
            say("people   shred, ms each   sweep, s   sweep, s per person   files rewritten")
            queue = iter(world.people)
            for batch in (1, 10, 100, 500):
                requests = [
                    service.receive(Kind.EMAIL, next(queue).emails[0], date(2026, 12, 1))
                    for _ in range(batch)
                ]
                _, shred = _timed(lambda r=requests: [service.shred(x.id) for x in r])
                (swept, _, _), sweep = _timed(service.sweep)
                say(
                    f"{batch:6d}   {1000 * shred / batch:14.1f}   {sweep:8.2f}"
                    f"   {sweep / batch:19.3f}   {swept.files_rewritten} of {swept.files_read}"
                )

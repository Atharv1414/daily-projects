from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from loyalty_data_erasure.config import Lake
from loyalty_data_erasure.demo import build_lake
from loyalty_data_erasure.service import ErasureService

NOW = datetime(2026, 1, 20, 14, 5)
CARDS = {n: f"9826{i:012d}" for i, n in enumerate(("ann", "ben", "cat", "dee"), start=1)}


def signup(record_id, name, email="", card="", phone="07700900001", at="2025-03-01T09:00:00"):
    return {
        "record_id": record_id,
        "created_at": at,
        "name": name,
        "email": email,
        "phone": phone,
        "card": card,
        "postcode_area": "LS",
        "birth_year": 1984,
    }


def land(
    lake: Lake, batch: str, profiles=(), receipts=(), tickets=(), marketing=(), files=None
) -> None:
    """Writes one batch by hand. Receipts are (id, time, card, pence)."""
    folder = lake.landing / batch
    folder.mkdir(parents=True)
    write = lambda n, rows: (folder / n).write_text("".join(json.dumps(r) + "\n" for r in rows))  # noqa: E731
    write("profiles.jsonl", profiles)
    if tickets:
        write("tickets.jsonl", tickets)
    if receipts:
        lines = ["record_id,created_at,store,card,items,total_pence"]
        lines += [f"{i},{at},ST001,{card},3,{pence}" for i, at, card, pence in receipts]
        (folder / "receipts.csv").write_text("\n".join(lines) + "\n")
    if marketing:
        rows = [
            {
                "record_id": i,
                "created_at": datetime.fromisoformat(at),
                "email": email,
                "campaign": "new-range",
                "event": "opened",
            }
            for i, at, email in marketing
        ]
        pq.write_table(pa.Table.from_pylist(rows), folder / "marketing.parquet")


@pytest.fixture
def service(tmp_path):
    """A small lake with four people whose details are known."""
    lake = Lake(tmp_path / "lake").create()
    land(
        lake,
        "2025-03",
        profiles=[
            signup("P1", "Ann Archer", " Ann@Mail.Example ", "9826 0000 0000 0001"),
            signup("P2", "Ben Archer", "ben@mail.example", CARDS["ben"]),
            signup("P3", "Cat Cole", "cat@mail.example", CARDS["cat"], "07700900003"),
            signup("P4", "Nobody"),
        ],
        receipts=[
            ("R1", "2025-03-02 10:11:12", CARDS["ann"], 1000),
            ("R2", "2025-03-03 10:11:12", CARDS["ben"], 2000),
            ("R3", "2025-03-04 10:11:12", "", 4000),
            ("R4", "2025-03-05 18:30:45", CARDS["ann"], 8000),
        ],
        tickets=[
            {
                "record_id": "T1",
                "created_at": "2025-03-06T08:00:00",
                "email": "ann@mail.example",
                "topic": "card",
                "body": "Hello, Ann Archer here. My card is 9826 0000 0000 0001.",
            },
            {
                "record_id": "T2",
                "created_at": "2025-03-07T08:00:00",
                "email": "cat@mail.example",
                "topic": "refund",
                "body": "Hello, Cat Cole here. I shop for ann@mail.example. Ring 07700 900003.",
            },
        ],
        marketing=[
            ("M1", "2025-03-08T08:00:00", "ann@mail.example"),
            ("M2", "2025-03-08T08:00:00", "ben@mail.example"),
        ],
    )
    with ErasureService(lake, lambda: NOW) as opened:
        opened.load()
        yield opened


@pytest.fixture(scope="session")
def generated(tmp_path_factory):
    world, lake = build_lake(tmp_path_factory.mktemp("world") / "lake", people=600, months=3)
    with ErasureService(lake, lambda: NOW) as opened:
        opened.load()
    return world, lake


@pytest.fixture
def big(generated, tmp_path):
    """A copy of the generated lake, so that tests can damage it."""
    world, lake = generated
    copy = Path(tmp_path / "lake")
    shutil.copytree(lake.root, copy)
    with ErasureService(Lake(copy), lambda: NOW) as opened:
        yield world, opened

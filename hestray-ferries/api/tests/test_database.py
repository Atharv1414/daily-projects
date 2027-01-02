"""The constraints, the migrations, and what only a real MySQL can show."""

from __future__ import annotations

import json
import threading
from datetime import date

import pytest
from conftest import SAILING, booking
from fastapi.testclient import TestClient
from sqlalchemy import insert, select
from sqlalchemy.exc import DBAPIError

from hestray_api.app import create_app
from hestray_api.bookings import open_days
from hestray_api.contract import CONTRACT_PATH, build_contract
from hestray_api.db import bookings, make_engine, migrate
from hestray_api.packing import pack
from hestray_api.seed import seed
from hestray_api.ship import LANES

GOOD = {
    "reference": "AAAAAA", "code_hash": "x", "sailing_id": 1, "status": "confirmed",
    "board": 0, "alight": 1, "passengers": 1, "vehicle": "car", "length_cm": 450,
    "height_cm": 160, "lane": 1, "name": "A", "email": "a@b.c", "fare_pence": 1,
    "created_at": None,
}  # fmt: skip


@pytest.mark.parametrize(
    "change",
    [{"board": 1}, {"alight": 3}, {"passengers": 0}, {"lane": None}, {"status": "standby"},
     {"status": "lost", "lane": None}, {"vehicle": None}, {"length_cm": None},
     {"sailing_id": 999999}],
)  # fmt: skip
def test_the_database_refuses_nonsense(engine, clock, change):
    good = GOOD | {"created_at": clock()}
    with engine.begin() as conn:
        conn.execute(insert(bookings).values(**good))
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(insert(bookings).values(**good | {"reference": "BBBBBB"} | change))


def test_migrations_and_opening_days_can_be_repeated(engine):
    assert migrate(engine) == []
    assert open_days(engine, date(2027, 5, 12), 7) == 0
    assert open_days(engine, date(2027, 5, 12), 8) == 6


def test_seeded_sailings_can_all_be_loaded(engine, settings):
    assert seed(engine, settings) > 1000
    assert seed(engine, settings) == 0
    from hestray_api.bookings import as_item

    by_sailing: dict[int, list] = {}
    with engine.connect() as conn:
        for row in conn.execute(select(bookings)).mappings():
            by_sailing.setdefault(row["sailing_id"], []).append(row)
    for rows in by_sailing.values():
        current = {r["reference"]: r["lane"] for r in rows}
        assert pack(LANES, [as_item(r) for r in rows], current).lanes == current


def test_the_contract_is_up_to_date():
    assert json.loads(CONTRACT_PATH.read_text()) == build_contract()


def race(settings, bodies) -> list[int]:
    codes = []
    start = threading.Barrier(len(bodies))

    def go(n, body):
        client = TestClient(create_app(settings, make_engine(settings.database_url)))
        start.wait()
        headers = {"Idempotency-Key": body.pop("key", f"race-key-{n}")}
        codes.append(client.post("/api/bookings", json=body, headers=headers).status_code)

    threads = [threading.Thread(target=go, args=(n, b)) for n, b in enumerate(bodies)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return sorted(codes)


@pytest.mark.mysql
def test_ten_lorries_race_for_four_places(engine, settings):
    # Two long lorries fit in each of the two high lanes.
    bodies = [booking(("lorry", 1500, 370), email=f"r{n}@example.org") for n in range(10)]
    assert race(settings, bodies) == [201] * 4 + [409] * 6
    with engine.connect() as conn:
        lanes = conn.execute(select(bookings.c.lane)).scalars().all()
    assert sorted(lanes) == [2, 2, 3, 3]


@pytest.mark.mysql
def test_one_key_sent_six_times_at_once_books_once(engine, settings):
    assert race(settings, [booking() | {"key": "double-tap"} for _ in range(6)]) == [201] * 6
    with engine.connect() as conn:
        assert len(conn.execute(select(bookings.c.id)).all()) == 1


@pytest.mark.mysql
def test_the_usual_queries_use_an_index(engine, settings):
    seed(engine, settings)
    with engine.connect() as conn:
        conn.exec_driver_sql("analyze table bookings, sailings")

        def key(sql):
            return conn.exec_driver_sql("explain " + sql).mappings().first()["key"]

        assert key("select * from sailings where sail_date = '2027-05-14'") == "ix_sailings_day"
        by_sailing = "select * from bookings where sailing_id = 9 and status = 'confirmed'"
        assert key(by_sailing) == "ix_bookings_sailing"
    assert SAILING

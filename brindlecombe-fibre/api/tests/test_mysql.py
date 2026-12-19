"""Behaviour that only a real server can show: races and query plans. Skipped on SQLite."""

import threading

import pytest
from conftest import pledge_body
from fastapi.testclient import TestClient

from brindlecombe_fibre.app import create_app
from brindlecombe_fibre.db import make_engine

pytestmark = pytest.mark.mysql


def _race(settings, seeded, bodies):
    results = []
    barrier = threading.Barrier(len(bodies))

    def go(body):
        client = TestClient(create_app(settings, make_engine(settings.database_url)))
        barrier.wait()
        r = client.post("/api/pledges", json=body)
        results.append((r.status_code, r.json()))

    threads = [threading.Thread(target=go, args=(b,)) for b in bodies]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_concurrent_pledges_for_one_address_only_one_wins(settings, seeded, free_premises):
    pid = free_premises("BC-04")[0]
    bodies = [pledge_body(pid, email=f"racer{i}@example.org") for i in range(6)]
    codes = sorted(code for code, _ in _race(settings, seeded, bodies))
    assert codes == [201] + [409] * 5


def test_concurrent_threshold_crossing_confirms_exactly_once(settings, seeded, free_premises):
    ids = free_premises("BC-03")[:6]
    results = _race(settings, seeded, [pledge_body(i) for i in ids])
    assert all(code == 201 for code, _ in results)
    events = [body["triggered_build"] for _, body in results if body["triggered_build"]]
    assert len(events) == 1
    with seeded.connect() as conn:
        booked = conn.exec_driver_sql(
            "select booked from build_months where month = '2027-01'"
        ).scalar_one()
        confirmations = conn.exec_driver_sql(
            "select count(*) from area_events where kind = 'confirmed'"
        ).scalar_one()
    assert booked == 2 and confirmations == 1


def test_postcode_lookup_uses_the_index(seeded):
    with seeded.connect() as conn:
        plan = (
            conn.exec_driver_sql("explain select id from streets where postcode = 'BC2 4TL'")
            .mappings()
            .all()
        )
    assert plan[0]["key"] == "ix_streets_postcode"

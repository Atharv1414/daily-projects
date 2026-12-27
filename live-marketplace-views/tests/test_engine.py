"""The engine with its database: untidy events, crashes, and views that are redefined."""

from __future__ import annotations

import random

import pytest

from live_marketplace_views.cli import main
from live_marketplace_views.engine import Engine
from live_marketplace_views.errors import StateError
from live_marketplace_views.generator import EventStream, Scale
from live_marketplace_views.marketplace import TABLES, marketplace_views
from live_marketplace_views.oracle import Oracle
from live_marketplace_views.store import Store
from live_marketplace_views.zset import ZSet

VIEWS = marketplace_views()


class PowerCut(Exception):
    pass


@pytest.fixture(scope="module")
def history():
    stream = EventStream(Scale(1500), seed=3)
    return [*stream.catalogue(), *stream.trade(), *stream.corrections(10)]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "views.db"


def contents(store: Store, views=VIEWS) -> dict[str, ZSet]:
    return {name: store.read_view(name, plan.columns) for name, plan in views.items()}


def check(engine: Engine, store: Store) -> None:
    oracle = Oracle(TABLES, engine.tables)
    for name, plan in engine.circuit.views.items():
        verdict = oracle.compare(name, plan, store.read_view(name, plan.columns))
        assert verdict.agrees, verdict


def line(line_id=1, version=1, **changes):
    row = {
        "line_id": line_id,
        "listing_id": 1,
        "buyer_id": 1,
        "ordered_on": "2026-05-01",
        "quantity": 2,
        "unit_pence": 1000,
        "status": "placed",
    }
    return event("order_lines", version, {**row, **changes})


def event(table, version, row, op="upsert"):
    event.number += 1
    return {
        "event_id": f"t{event.number}",
        "table": table,
        "op": op,
        "version": version,
        "row": row,
    }


event.number = 0

SELLER = {"seller_id": 1, "seller_name": "Fern Kiln", "region": "Wales", "commission_bp": 1000}
LISTING = {"listing_id": 1, "seller_id": 1, "title": "Mug", "category": "ceramics"}


@pytest.fixture
def shop(path):
    """One seller with one listing, and a function that sends events and returns the day's line."""
    store = Store(path)
    engine = Engine(store, TABLES, VIEWS)
    store.append([event("sellers", 1, SELLER), event("listings", 1, LISTING)])

    def send(*events):
        store.append(events)
        engine.run()
        check(engine, store)
        return list(store.read_view("daily_sales", VIEWS["daily_sales"].columns))

    yield send
    store.close()


def test_whole_history_agrees_with_sql(history, path):
    store = Store(path)
    new, repeated = store.append(history)
    engine = Engine(store, TABLES, VIEWS, batch_size=300)
    reports = engine.run()
    assert repeated > 0
    assert sum(r.events for r in reports) == new
    assert sum(r.out_of_date for r in reports) > 0
    assert len(store.rejected()) == sum(r.rejected for r in reports) > 0
    check(engine, store)


def test_views_agree_with_each_other_after_every_batch(history, path):
    """All views change in one transaction, so no reader sees two different totals."""
    store = Store(path)
    store.append(history)
    engine = Engine(store, TABLES, VIEWS, batch_size=250)
    while engine.process_batch():
        views = contents(store)
        by_day = sum(row[5] for row in views["daily_sales"])
        by_seller = sum(row[5] for row in views["seller_scorecard"])
        assert by_day == by_seller


def test_crashes_anywhere_change_nothing(history, path, tmp_path):
    calm = Store(tmp_path / "calm.db")
    calm.append(history)
    Engine(calm, TABLES, VIEWS, batch_size=200).run()

    rnd = random.Random(5)

    def maybe_crash(batch):
        if rnd.random() < 0.35:
            raise PowerCut

    crashes = 0
    store = Store(path)
    store.append(history)
    while True:
        engine = Engine(
            store, TABLES, VIEWS, batch_size=200, snapshot_every=3, before_commit=maybe_crash
        )
        try:
            engine.run()
            break
        except PowerCut:
            crashes += 1
            store.close()
            store = Store(path)
    assert crashes >= 3
    assert contents(store) == contents(calm)
    assert store.rejected() == calm.rejected()
    assert store.progress() == calm.progress()


def test_an_engine_that_failed_refuses_to_go_on(history, path):
    def crash(batch):
        raise PowerCut

    store = Store(path)
    store.append(history[:100])
    engine = Engine(store, TABLES, VIEWS, before_commit=crash)
    with pytest.raises(PowerCut):
        engine.process_batch()
    with pytest.raises(StateError, match="Start a new engine"):
        engine.process_batch()


def test_snapshot_saves_the_replay(history, path):
    store = Store(path)
    store.append(history)
    engine = Engine(store, TABLES, VIEWS, snapshot_every=10_000)
    engine.run()
    assert Engine(store, TABLES, VIEWS).replayed == len(store.events(0))
    engine.save_snapshot()
    restarted = Engine(store, TABLES, VIEWS)
    assert restarted.replayed == 0
    store.append([event("sellers", 2, {**SELLER, "region": "Scotland"})])
    restarted.run()
    check(restarted, store)


def test_new_definitions_rebuild_the_views(history, path):
    store = Store(path)
    store.append(history)
    Engine(store, TABLES, {"daily_sales": VIEWS["daily_sales"]}, snapshot_every=1).run()
    engine = Engine(store, TABLES, VIEWS)
    assert engine.position > 0
    check(engine, store)
    fewer = {"daily_buyers": VIEWS["daily_buyers"]}
    check(Engine(store, TABLES, fewer), store)
    with pytest.raises(Exception, match="no such table"):
        store.read_view("daily_sales", VIEWS["daily_sales"].columns)


def test_refund_that_overtakes_its_order(shop):
    refund = {"refund_id": 1, "line_id": 1, "refund_pence": 500}
    assert shop(event("refunds", 1, refund)) == []
    assert shop(line()) == [("2026-05-01", "Wales", 1, 2000, 500, 1500)]


def test_price_corrected_below_what_was_refunded(shop):
    refund = {"refund_id": 1, "line_id": 1, "refund_pence": 1500}
    sold = shop(line(), event("refunds", 1, refund), line(version=2, unit_pence=333))
    assert sold == [("2026-05-01", "Wales", 1, 666, 1500, -834)]


def test_late_versions_and_deletions(shop):
    assert shop(line(version=3, quantity=3)) == [("2026-05-01", "Wales", 1, 3000, 0, 3000)]
    assert shop(line(version=2, quantity=9)) == [("2026-05-01", "Wales", 1, 3000, 0, 3000)]
    assert shop(event("order_lines", 4, {"line_id": 1}, op="delete")) == []
    assert shop(line(version=3)) == []  # the deletion is remembered
    assert shop(line(version=5)) == [("2026-05-01", "Wales", 1, 2000, 0, 2000)]


def test_first_of_two_events_with_the_same_version_wins(shop):
    shop(line(quantity=3))
    assert shop(line(quantity=9)) == [("2026-05-01", "Wales", 1, 3000, 0, 3000)]


def test_moving_a_seller_moves_their_history(shop):
    shop(line(1), line(2, ordered_on="2026-05-02"))
    moved = shop(event("sellers", 2, {**SELLER, "region": "Scotland"}))
    assert {row[1] for row in moved} == {"Scotland"}


def test_listing_without_a_category(shop):
    assert shop(event("listings", 2, {**LISTING, "category": None}), line()) != []


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (line(quantity=0), "below 1"),
        (line(unit_pence=True), "should be int"),
        (line(unit_pence=2**60), "too large"),
        (line(status="lost"), "not one of"),
        (line(buyer_id=None), "buyer_id is missing"),
        (line(colour="red"), "unknown column colour"),
        (line(version=0), "whole number from 1"),
        (event("prices", 1, {}), "unknown table 'prices'"),
        (event("sellers", 1, SELLER, op="patch"), "upsert or delete"),
        (event("sellers", 1, [1]), "row should be an object"),
    ],
)
def test_bad_events_are_set_aside_and_the_rest_goes_on(path, bad, reason):
    store = Store(path)
    good = [event("sellers", 1, SELLER), event("listings", 1, LISTING), line()]
    store.append([bad, *good])
    engine = Engine(store, TABLES, VIEWS)
    (report,) = engine.run()
    assert report.rejected == 1
    assert reason in store.rejected()[0][1]
    assert len(store.read_view("daily_sales", VIEWS["daily_sales"].columns)) == 1


def test_change_feed_rebuilds_the_view(history, path):
    store = Store(path)
    store.append(history)
    Engine(store, TABLES, VIEWS, batch_size=300).run()
    copy = ZSet()
    for _, row, weight in store.changes("category_leaders", after_batch=0):
        copy.add(row, weight)
    assert copy == store.read_view("category_leaders", VIEWS["category_leaders"].columns)


def test_change_feed_forgets_old_batches(history, path):
    store = Store(path)
    store.append(history)
    reports = Engine(store, TABLES, VIEWS, batch_size=300, keep_change_batches=2).run()
    batches = {batch for batch, _, _ in store.changes("daily_sales", after_batch=0)}
    assert batches <= {reports[-1].batch, reports[-1].batch - 1}


def test_damaged_view_is_noticed(history, path):
    store = Store(path)
    store.append([event("sellers", 1, SELLER), event("listings", 1, LISTING), line()])
    engine = Engine(store, TABLES, VIEWS)
    engine.run()
    store._db.execute('DELETE FROM "view__daily_sales"')
    store.append([line(version=2, quantity=5)])
    with pytest.raises(StateError, match="should contain"):
        engine.run()


def test_command_line(tmp_path, capsys):
    assert main(["generate", "--lines", "200"]) == 0
    events = tmp_path / "events.jsonl"
    events.write_text(capsys.readouterr().out, encoding="utf-8")
    database = str(tmp_path / "shop.db")
    assert main(["run", database, str(events)]) == 0
    first = capsys.readouterr().out
    assert "refund_watchlist" in first and "missing" not in first
    assert main(["run", database, str(events)]) == 0
    assert "0 new events" in capsys.readouterr().out
    assert main(["run", database, str(tmp_path / "none.jsonl")]) == 1
    assert main(["demo", "--lines", "4000"]) == 0

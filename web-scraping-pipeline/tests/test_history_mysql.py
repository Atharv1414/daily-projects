"""Behaviour that depends on earlier runs: quality checks, delisting, replay and upgrades."""

import json
import shutil
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ROOT

from harvest import clean as clean_module
from harvest.cli import main
from harvest.http import Fetcher
from harvest.pipeline import replay_source, run_source

DAY1 = datetime(2026, 1, 1, 6, tzinfo=UTC)
TRAVEL = "/catalogue/category/travel/index.html"
TRAVEL2 = "/catalogue/category/travel/page-2.html"
POETRY = "/catalogue/category/poetry/index.html"


@pytest.fixture
def crawl(config, db, archive):
    def run(day=0, name="books", **options):
        now = DAY1 + timedelta(days=day)
        return run_source(name, config, Fetcher(config.http), db, archive, now=now, **options)

    return run


@pytest.fixture
def replay(config, db, archive):
    def run(crawled, name="books", **options):
        return replay_source(name, config, archive, crawled.archived_as, db, **options)

    return run


def listed(db):
    return {title for (title,) in db.query("SELECT title FROM current_book")}


def prices(db, title):
    rows = db.query(
        "SELECT observed_on, price_pence FROM book_price JOIN book b ON b.id = book_id "
        "WHERE title = %s ORDER BY observed_on",
        (title,),
    )
    return {day.day: price for day, price in rows}


def drop_poetry(site):
    """The home page loses a category, and D Book is in no other."""
    site.pages["/"] = site.pages["/"].replace(
        '<li><a href="/catalogue/category/poetry/index.html"> Poetry </a></li>', ""
    )


def drop_travel(site):
    site.pages["/"] = site.pages["/"].replace(
        '<li><a href="/catalogue/category/travel/index.html"> Travel </a></li>', ""
    )


# Quality checks


def test_losing_half_the_catalogue_blocks_the_load(site, crawl, db):
    crawl()
    drop_travel(site)  # 4 books become 2, and every page and record is still valid
    report = crawl(1)
    assert report.status == "failed" and "volume_drop is 50%" in report.message
    assert len(listed(db)) == 4
    row = db.query("SELECT value, passed, accepted FROM quality_check WHERE name = 'volume_drop'")
    assert row == [(0.5, 0, 0)]


def test_a_blocked_crawl_can_be_accepted_without_crawling_again(site, crawl, replay, db):
    crawl()
    drop_travel(site)
    blocked = crawl(1)
    hits = site.hits.total()
    assert replay(blocked, accept=["volume_drop"]).status == "succeeded"
    assert site.hits.total() == hits
    assert listed(db) == {"A Book", "D Book"}
    # The accepted size is now normal, so the next day passes by itself.
    assert crawl(2).status == "succeeded"


def test_every_price_moving_blocks_the_load(site, crawl, db):
    crawl()
    for path in (TRAVEL, TRAVEL2, POETRY):
        site.pages[path] = site.pages[path].replace("51.77", "5,177.00").replace("9.99", "999.00")
    report = crawl(1)
    assert report.status == "failed" and "price_shift" in report.message
    assert prices(db, "A Book") == {1: 5177}


def test_one_price_moving_does_not(site, crawl, db):
    crawl()
    site.pages[TRAVEL2] = site.pages[TRAVEL2].replace("9.99", "99.90")
    assert crawl(1).status == "succeeded"
    assert prices(db, "C Book") == {1: 999, 2: 9990}


# Delisting


def test_books_that_vanish_are_delisted_and_can_return(site, crawl, db):
    crawl()
    before = site.pages["/"]
    drop_poetry(site)
    assert crawl(1).status == "succeeded"
    assert "D Book" not in listed(db) and len(listed(db)) == 3
    assert db.query("SELECT title, observed_on FROM book_status WHERE NOT listed") == [
        ("D Book", DAY1.date())
    ]
    site.pages["/"] = before
    crawl(2)
    assert "D Book" in listed(db)
    assert prices(db, "D Book") == {1: 5177, 3: 5177}  # the gap shows when it was away


def test_a_partial_run_delists_nothing(site, crawl, db):
    crawl()
    site.faults[TRAVEL2] = [(404, {})]
    assert crawl(1).status == "partial"
    assert len(listed(db)) == 4


def test_a_rejected_record_is_not_a_delisted_book(site, crawl, db, config):
    config = config.model_copy(update={"max_reject_rate": 0.5})
    crawl()
    site.pages[TRAVEL2] = site.pages[TRAVEL2].replace("£9.99", "POA")
    report = run_source("books", config, Fetcher(config.http), db, now=DAY1 + timedelta(days=1))
    assert (report.status, report.rejected) == ("succeeded", 1)
    assert "C Book" in listed(db)


# Replay


def test_a_parser_fix_corrects_past_days(site, crawl, replay, db, monkeypatch):
    real = clean_module.pence
    monkeypatch.setattr(clean_module, "pence", lambda v: (real(v) or 0) + 1 or None)
    crawls = [crawl(day) for day in (0, 1)]
    assert prices(db, "A Book") == {1: 5178, 2: 5178}
    monkeypatch.undo()
    for crawled in crawls:
        assert replay(crawled).status == "succeeded"
    assert prices(db, "A Book") == {1: 5177, 2: 5177}
    kinds = db.query("SELECT kind, COUNT(*) FROM pipeline_run GROUP BY kind ORDER BY kind")
    assert kinds == [("crawl", 2), ("replay", 2)]


def test_replaying_an_old_crawl_does_not_undo_newer_data(site, crawl, replay, db):
    old = crawl()
    old_quotes = crawl(name="quotes")
    site.pages[TRAVEL2] = site.pages[TRAVEL2].replace("star-rating One", "star-rating Four")
    site.pages["/quotes/"] = site.pages["/quotes/"].replace("Kindness", "Warmth")
    crawl(1)
    crawl(1, "quotes")
    replay(old)
    replay(old_quotes, "quotes")
    assert db.query("SELECT rating FROM book WHERE title = 'C Book'") == [(4,)]
    tags = {t for (t,) in db.query("SELECT name FROM tag JOIN quote_tag ON tag_id = id")}
    assert tags == {"life", "warmth"}
    assert len(listed(db)) == 4


def test_replaying_a_lost_day_fills_the_gap(site, crawl, replay, db):
    crawled = [crawl(day) for day in (0, 1, 2)]
    db.query("DELETE FROM book_price WHERE observed_on = '2026-01-02'")
    replay(crawled[1])
    assert prices(db, "A Book") == {1: 5177, 2: 5177, 3: 5177}


# Upgrading and operating


def test_upgrading_a_version_1_database_keeps_its_data(db, tmp_path):
    name = db.query("SELECT DATABASE()")[0][0]
    for sql in (f"DROP DATABASE {name}", f"CREATE DATABASE {name}", f"USE {name}"):
        db.query(sql)
    shutil.copy(ROOT / "schema/001_initial.sql", tmp_path)
    assert db.migrate(tmp_path) == ["001_initial.sql"]
    for sql in (
        "INSERT INTO pipeline_run (id, source, status, started_at, loaded) VALUES "
        "(1, 'books', 'succeeded', '2025-12-01 06:15:00', 2), "
        "(2, 'books', 'succeeded', '2025-12-02 06:15:00', 1)",
        "INSERT INTO category VALUES (1, 'Travel')",
        "INSERT INTO book VALUES (1, 'a_1', 'A', 'u', 1, 3, 1, 2), "
        "(2, 'b_2', 'B', 'u', 1, 3, 1, 1)",
        "INSERT INTO book_price VALUES (1, '2025-12-01', 500, 1), (1, '2025-12-02', 400, 1), "
        "(2, '2025-12-01', 900, 1)",
    ):
        db.query(sql)
    assert db.migrate(ROOT / "schema") == ["002_history_and_quality.sql"]
    assert db.query("SELECT title, price_gbp FROM current_book") == [("A", 4)]
    assert db.volumes("books", DAY1) == [1, 2]
    assert db.prices(DAY1.date()) == {"a_1": 400, "b_2": 900}
    assert db.last_load("books") == datetime(2025, 12, 2, 6, 15, tzinfo=UTC)


def test_cli_run_replay_and_status(site, db, tmp_path, capsys):
    path = tmp_path / "c.yaml"
    path.write_text(
        f"http: {{requests_per_second: 1000}}\narchive: {tmp_path / 'raw'}\n"
        f"sources:\n  books: {{url: '{site.url}/'}}\n"
    )

    def harvest(*args):
        code = main(["--config", str(path), *args])
        return code, [json.loads(line) for line in capsys.readouterr().out.splitlines()]

    code, [found] = harvest("status")
    assert (code, found["state"]) == (2, "never loaded")
    assert main(["--config", str(path), "replay", "books"]) == 1
    assert "there are: none" in capsys.readouterr().err
    assert harvest("run")[0] == 0
    assert harvest("run")[1][0]["unchanged_pages"] == 3
    code, reports = harvest("replay", "books", "--all")
    assert code == 0 and [r["loaded"] for r in reports] == [4, 4]
    code, [found] = harvest("status")
    assert (code, found["state"]) == (0, "ok")
    assert harvest("status", "--max-age-hours", "0")[0] == 2
    # A failed crawl is noticed at once, although the data is still fresh.
    drop_travel(site)
    assert harvest("run")[0] == 2
    code, [found] = harvest("status")
    assert (code, found["state"]) == (2, "failing")
    assert harvest("replay", "books", "--accept", "volume_drop")[0] == 0
    assert harvest("status")[0] == 0


def test_a_dry_run_writes_nothing(site, tmp_path, capsys):
    path = tmp_path / "c.yaml"
    path.write_text(f"archive: {tmp_path / 'raw'}\nsources:\n  books: {{url: '{site.url}/'}}\n"
                    "http: {requests_per_second: 1000}\n")  # fmt: skip
    assert main(["--config", str(path), "run", "--dry-run"]) == 0
    assert not (tmp_path / "raw").exists()

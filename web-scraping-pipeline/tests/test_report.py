import re
from datetime import UTC, date, datetime, timedelta
from html.parser import HTMLParser

import pytest
from hypothesis import given
from hypothesis import strategies as st

from harvest.cli import main
from harvest.health import Health
from harvest.http import Fetcher
from harvest.pipeline import replay_source, run_source
from harvest.report import (
    Move,
    Report,
    Run,
    axis_top,
    biggest_moves,
    change,
    crawl_columns,
    gather,
    missed_crawls,
    move_columns,
    render,
)

DAY1 = datetime(2026, 1, 1, 6, tzinfo=UTC)
END = date(2026, 1, 5)
HOSTILE = """</script><script>alert(1)</script><img src=x onerror=alert(2)>"'&"""
TRAVEL2 = "/catalogue/category/travel/page-2.html"


def make_run(day=1, source="books", status="succeeded", loaded=10, **changes):
    values = {
        "source": source,
        "kind": "crawl",
        "status": status,
        "crawled_at": datetime(2026, 1, day, 6),
        "seconds": 5,
        "pages": 3,
        "unchanged_pages": 1,
        "failed_pages": 0,
        "loaded": loaded,
        "rejected": 0,
        "message": None,
        "accepted": None,
    }
    return Run(**values | changes)


def make_move(title="T", was=1000, now=1100, day=2, url=None):
    return Move(title, url or f"https://x.test/{title}", "Travel", date(2026, 1, day), was, now)


def make_report(runs=(), moves=(), sources=None, end=END):
    newest_first = sorted(runs, key=lambda r: r.crawled_at, reverse=True)
    sources = sources or [Health("books", "ok", "2026-01-05T06:00:00+00:00", 2.0)]
    now = datetime(2026, 1, 5, 8, tzinfo=UTC)
    return Report(sources, newest_first, list(moves), date(2026, 1, 1), end, now)


class Elements(HTMLParser):
    """What a browser would see: tags with their attributes, and the text between them."""

    def __init__(self, page):
        super().__init__()
        self.tags, self.text = [], ""
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text += data

    def named(self, tag):
        return [attrs for name, attrs in self.tags if name == tag]


# The page


def test_scraped_text_cannot_become_markup():
    page = Elements(
        render(
            make_report(
                [make_run(status="failed", message=HOSTILE), make_run(2)],
                [make_move(HOSTILE, url="javascript:alert(3)")],
                [Health(HOSTILE, "failing", None, 1.0, HOSTILE)],
            ),
            note=HOSTILE,
        )
    )
    assert len(page.named("script")) == 1 and not page.named("img")
    assert not any(name.startswith("on") for _, attrs in page.tags for name in attrs)
    assert not page.named("a")  # not a web address, so shown as plain text
    assert HOSTILE in page.text


def test_the_page_needs_no_network():
    page = render(make_report([make_run()], [make_move()]))
    outside = re.findall(r"""(?:src|@import|url\()\s*=?\s*["']?(?:https?:)?//""", page)
    assert not outside and not Elements(page).named("link")


@pytest.mark.parametrize(
    "runs,moves", [([], []), ([make_run()], []), ([make_run()], [make_move()])]
)
def test_quiet_periods_still_make_a_page(runs, moves):
    text = Elements(render(make_report(runs, moves))).text
    assert ("Nothing has been crawled" in text) == (not runs)
    assert ("No book changed price" in text) == (not moves)


def test_a_first_day_has_no_charts():
    page = Elements(render(make_report([make_run()], [make_move(day=1)], end=date(2026, 1, 1))))
    assert not [a for a in page.named("div") if "data-chart" in a]
    assert "Charts appear from the second day" in page.text
    assert "report for 1 Jan 2026" in page.text


@pytest.mark.parametrize(
    "states,headline",
    [
        (["ok", "partial"], "Every source is up to date"),
        (["ok", "stale"], "b needs attention"),
        (["failing", "stale", "never loaded"], "a, b and c need attention"),
    ],
)
def test_the_headline_names_what_needs_attention(states, headline):
    sources = [Health(name, state) for name, state in zip("abc", states, strict=False)]
    assert headline in Elements(render(make_report(sources=sources))).text


# The charts


@given(st.integers(0, 10**7))
def test_axes_hold_every_value_and_split_in_half(value):
    top = axis_top(value)
    assert top >= value and top % 2 == 0
    assert value < 2 or top <= value * 1.5 + 1  # no chart is mostly empty


def test_a_day_shows_its_last_crawl_and_gaps_are_kept():
    late = make_run(2, loaded=8, crawled_at=datetime(2026, 1, 2, 18))
    runs = [make_run(1), make_run(2), late, make_run(4, status="failed", loaded=0)]
    columns, top = crawl_columns(make_report(runs), "books")
    assert [c.state for c in columns] == ["succeeded", "succeeded", "none", "failed", "none"]
    assert top == 10 and [c.up for c in columns] == [100, 80, 0, 0, 0]


def test_a_crawl_in_progress_is_not_a_result():
    columns, _ = crawl_columns(make_report([make_run(1, status="running", loaded=0)]), "books")
    assert columns[0].state == "none"


def test_missed_days_are_reported_once_for_all_sources():
    runs = [make_run(d, s) for d in (1, 2, 4, 5) for s in ("a", "b")] + [make_run(5, "c")]
    report = make_report(runs)
    charts = [(name, *crawl_columns(report, name)) for name in "abc"]
    assert missed_crawls(charts) == ["No crawl of a and b on 3 Jan.", "No crawl of c on 4 days."]


def test_rises_and_drops_share_one_scale():
    moves = [make_move(str(n)) for n in range(40)] + [make_move("down", now=900)]
    columns, up, down = move_columns(make_report(moves=moves))
    assert (up, down) == (40, 8)
    assert (columns[1].up, columns[1].down) == (100, 12.5)
    assert (columns[1].value, columns[1].note) == ("40 rises", "1 drop")


def test_each_book_is_listed_once_by_its_biggest_move():
    sale = [make_move("A", 1000, 700, 2), make_move("A", 700, 1000, 3), make_move("B", 100, 110)]
    assert [(m.title, m.day.day) for m in biggest_moves(sale)] == [("A", 2), ("B", 2)]


def test_a_fall_and_the_rise_that_undoes_it_are_the_same_size():
    assert make_move(was=1000, now=700).size == make_move(was=700, now=1000).size


def test_changes_are_never_shown_as_zero():
    assert [change(x) for x in (0.5, -0.5, 0.001, -0.001, 99)] == [
        "+50%", "−50%", "+<1%", "−<1%", "+9,900%",
    ]  # fmt: skip


# With a database


@pytest.fixture
def month(site, config, db, archive):
    """Three crawls: a price change on day 2, then a page that fails on day 3."""

    def crawl(day):
        now = DAY1 + timedelta(days=day)
        return run_source("books", config, Fetcher(config.http), db, archive, now=now)

    crawl(0)
    site.pages[TRAVEL2] = site.pages[TRAVEL2].replace("9.99", "4.99")
    second = crawl(1)
    site.faults[TRAVEL2] = [(404, {})]
    crawl(2)
    return second


def look(db, days, now=DAY1 + timedelta(days=2, hours=2)):
    return gather(db, ["books"], now, days, timedelta(hours=26))


def test_gather_reads_runs_and_moves(db, month):
    report = look(db, 30)
    assert report.start == DAY1.date()  # not 30 days of crawls that were never due
    assert [r.status for r in report.runs] == ["partial", "succeeded", "succeeded"]
    [move] = report.moves
    assert (move.title, move.was, move.now, move.day) == ("C Book", 999, 499, date(2026, 1, 2))
    assert report.sources[0].state == "partial"


def test_moves_compare_with_prices_from_before_the_period(db, month):
    report = look(db, 2)
    assert report.start == date(2026, 1, 2)
    assert [m.was for m in report.moves] == [999]


def test_a_replay_updates_its_day_without_adding_a_crawl(db, month, config, archive):
    replay_source("books", config, archive, month.archived_as, db)
    report = look(db, 30)
    assert len(report.runs) == 4
    page = Elements(render(report)).text
    assert "3 crawls in 3 days" in page and "Replayed from the archive" in page


def test_an_accepted_check_is_explained(db, month):
    db.query("UPDATE quality_check SET passed = 0, accepted = 1 WHERE run_id = 2")
    accepted = [r for r in look(db, 30).runs if r.accepted]
    assert len(accepted) == 1 and not accepted[0].clean
    assert accepted[0].accepted == "price_shift, reject_rate, volume_drop"
    assert "Accepted by hand" in Elements(render(look(db, 30))).text


def test_cli_writes_the_report(site, db, tmp_path, capsys):
    config, output = tmp_path / "c.yaml", tmp_path / "out.html"
    config.write_text(
        f"http: {{requests_per_second: 1000}}\nsources:\n  books: {{url: '{site.url}/'}}\n"
    )
    assert main(["--config", str(config), "run"]) == 0
    assert main(["--config", str(config), "report", "--output", str(output)]) == 0
    assert "Every source is up to date" in output.read_text(encoding="utf-8")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["c.yaml", "out.html"]
    missing = str(tmp_path / "none" / "out.html")
    assert main(["--config", str(config), "report", "--output", missing]) == 1
    with pytest.raises(SystemExit):
        main(["report", "--days", "1"])

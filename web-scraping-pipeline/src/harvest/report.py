"""One HTML file showing recent crawls and price moves. It needs no server and no network."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from math import ceil
from statistics import median
from typing import NamedTuple

from jinja2 import Environment, PackageLoader, StrictUndefined

from .db import Database
from .health import Health, check_sources

BIGGEST = 12
DATE_LABELS = 6

RUNS = """
SELECT r.source, r.kind, r.status, r.crawled_at,
       TIMESTAMPDIFF(SECOND, r.started_at, r.finished_at), r.pages, r.unchanged_pages,
       r.failed_pages, r.loaded, r.rejected, r.message,
       (SELECT GROUP_CONCAT(q.name ORDER BY q.name SEPARATOR ', ') FROM quality_check q
        WHERE q.run_id = r.id AND q.accepted AND NOT q.passed)
FROM pipeline_run r WHERE r.observed_on BETWEEN %s AND %s
ORDER BY r.crawled_at DESC, r.id DESC
"""

# The previous price may be from before the period, so the period is applied after LAG.
MOVES = """
SELECT b.title, b.url, c.name, m.observed_on, m.previous, m.price_pence
FROM (SELECT book_id, observed_on, price_pence,
             LAG(price_pence) OVER (PARTITION BY book_id ORDER BY observed_on) AS previous
      FROM book_price) m
JOIN book b ON b.id = m.book_id
JOIN category c ON c.id = b.category_id
WHERE m.previous <> m.price_pence AND m.observed_on BETWEEN %s AND %s
ORDER BY m.observed_on, b.title
"""


class Run(NamedTuple):
    source: str
    kind: str
    status: str
    crawled_at: datetime
    seconds: int | None
    pages: int
    unchanged_pages: int
    failed_pages: int
    loaded: int
    rejected: int
    message: str | None
    accepted: str | None

    @property
    def clean(self) -> bool:
        return self.status == "succeeded" and not self.accepted

    @property
    def note(self) -> str:
        """The message, without the part that the page already shows as the result."""
        return (self.message or "").removesuffix("; nothing loaded")


class Move(NamedTuple):
    title: str
    url: str
    category: str
    day: date
    was: int
    now: int

    @property
    def change(self) -> float:
        return self.now / self.was - 1

    @property
    def size(self) -> float:
        """The same for a fall and the rise that undoes it, though -30% is undone by +43%."""
        return max(self.was, self.now) / min(self.was, self.now)

    @property
    def link(self) -> str | None:
        return self.url if self.url.startswith(("https://", "http://")) else None


@dataclass(frozen=True)
class Report:
    sources: list[Health]
    runs: list[Run]  # newest first
    moves: list[Move]  # oldest first
    start: date
    end: date
    generated: datetime

    @property
    def days(self) -> list[date]:
        return [self.start + timedelta(n) for n in range((self.end - self.start).days + 1)]

    @property
    def headline(self) -> str:
        names = [s.source for s in self.sources if not s.healthy]
        if not names:
            return "Every source is up to date"
        verb = "needs" if len(names) == 1 else "need"
        return f"{listed(names)} {verb} attention"


@dataclass(frozen=True)
class Column:
    """One day of a chart. Heights are shares of the axis, from 0 to 100."""

    day: date
    state: str
    up: float
    down: float
    value: str
    note: str


def gather(
    db: Database, sources: Sequence[str], now: datetime, days: int, max_age: timedelta
) -> Report:
    end = now.astimezone(UTC).date()
    start = end - timedelta(days - 1)
    first = db.query("SELECT MIN(observed_on) FROM pipeline_run")[0][0]
    if first:  # days before the pipeline existed are not missed crawls
        start = min(max(start, first), end)
    return Report(
        sources=check_sources(db, sources, now, max_age),
        runs=[Run(*row) for row in db.query(RUNS, (start, end))],
        moves=[Move(*row) for row in db.query(MOVES, (start, end))],
        start=start,
        end=end,
        generated=now,
    )


def axis_top(value: int) -> int:
    """The next round number that also has a whole number half-way."""
    size = 1
    while True:
        for step in (2, 3, 4, 6, 8, 10, 12, 16):
            if step * size >= value and step * size % 2 == 0:
                return step * size
        size *= 10


def crawl_columns(report: Report, source: str) -> tuple[list[Column], int]:
    """The last crawl of each day, as left by its latest replay."""
    latest: dict[date, Run] = {}
    for run in report.runs:
        if run.source == source and run.status != "running":
            latest.setdefault(run.crawled_at.date(), run)
    top = axis_top(max((r.loaded for r in latest.values()), default=0))
    columns = []
    for day in report.days:
        run = latest.get(day)
        if run is None:
            columns.append(Column(day, "none", 0, 0, "No crawl", ""))
            continue
        value = "Nothing loaded" if run.status == "failed" else count(run.loaded, "record")
        columns.append(Column(day, run.status, 100 * run.loaded / top, 0, value, run.note))
    return columns, top


def missed_crawls(charts: Sequence[tuple[str, list[Column], int]]) -> list[str]:
    """One sentence for each set of days, because cron usually misses every source at once."""
    names: dict[tuple[date, ...], list[str]] = {}
    for name, columns, _top in charts:
        if days := tuple(c.day for c in columns if c.state == "none"):
            names.setdefault(days, []).append(name)
    return [
        f"No crawl of {listed(who)} on "
        + (listed([short_day(d) for d in days]) if len(days) <= 3 else count(len(days), "day"))
        + "."
        for days, who in names.items()
    ]


def biggest_moves(moves: Sequence[Move]) -> list[Move]:
    """Each book once, or a sale would fill the list with the same books going down and up."""
    best: dict[str, Move] = {}
    for move in sorted(moves, key=lambda m: m.size, reverse=True):
        best.setdefault(move.url, move)
    return list(best.values())[:BIGGEST]


def move_columns(report: Report) -> tuple[list[Column], int, int]:
    rises = dict.fromkeys(report.days, 0)
    drops = dict.fromkeys(report.days, 0)
    for move in report.moves:
        (rises if move.change > 0 else drops)[move.day] += 1
    most_up, most_down = max(rises.values()), max(drops.values())
    # Both halves share one scale. Neither gets too thin for its axis label.
    up = axis_top(max(most_up, most_down // 5))
    down = axis_top(max(most_down, most_up // 5))
    columns = [
        Column(
            day,
            "moved" if rises[day] or drops[day] else "none",
            100 * rises[day] / up,
            100 * drops[day] / down,
            count(rises[day], "rise"),
            count(drops[day], "drop"),
        )
        for day in report.days
    ]
    return columns, up, down


def render(report: Report, note: str | None = None) -> str:
    """`note` is shown at the top, for example to say that the data is not real."""
    environment = Environment(
        # Titles and messages come from other people's websites, so everything is escaped.
        autoescape=True,
        loader=PackageLoader("harvest", "templates"),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters |= {"day": short_day, "pounds": pounds, "change": change, "count": count}
    biggest = biggest_moves(report.moves)
    charts = [(s.source, *crawl_columns(report, s.source)) for s in report.sources]
    move_days, rise_top, drop_top = move_columns(report)
    crawls = {(r.source, r.crawled_at) for r in report.runs}
    return environment.get_template("report.html").render(
        report=report,
        note=note,
        charts=charts,
        crawls=len(crawls),
        problems=[r for r in report.runs if not r.clean and r.status != "running"],
        missed=missed_crawls(charts),
        label_every=ceil(len(report.days) / DATE_LABELS),
        move_days=move_days,
        rise_top=rise_top,
        drop_top=drop_top,
        rises=sum(m.change > 0 for m in report.moves),
        drops=sum(m.change < 0 for m in report.moves),
        typical=median(abs(m.change) for m in report.moves) if report.moves else 0,
        biggest=biggest,
        price_top=axis_top(ceil(max((max(m.was, m.now) for m in biggest), default=0) / 100)),
    )


def listed(names: Sequence[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def short_day(value: date) -> str:
    return f"{value.day} {value:%b}"


def pounds(pence: int) -> str:
    return f"£{pence / 100:,.2f}"


def change(share: float) -> str:
    """A real minus sign, and never a misleading 0% for a price that did move."""
    size = abs(share) * 100
    text = "<1" if size < 1 else f"{size:,.0f}"
    return f"{'−' if share < 0 else '+'}{text}%"


def count(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"

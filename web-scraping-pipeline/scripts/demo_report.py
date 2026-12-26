"""Write docs/demo-report.html from a simulated month.

    scripts/test_mysql.sh .venv/bin/python scripts/demo_report.py

The practice sites never change, so a report on them has no price moves. This serves an invented
shop from the tests' local website and sends it through the real pipeline once per simulated day.
"""

import logging
import random
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from fakesite import NEXT, FakeSite, book, quote  # noqa: E402

from harvest.archive import Archive  # noqa: E402
from harvest.config import Config, HttpConfig  # noqa: E402
from harvest.db import Database  # noqa: E402
from harvest.http import Fetcher  # noqa: E402
from harvest.pipeline import replay_source, run_source  # noqa: E402
from harvest.report import gather, render  # noqa: E402

LAST_DAY = date(2026, 12, 24)
DAYS = 30
CATEGORIES = ("Crime", "Fantasy", "History", "Poetry", "Science", "Travel")
FIRST = ("Lantern", "Salt", "Winter", "Copper", "Paper", "Harbour", "Midnight", "Orchard")
SECOND = ("Atlas", "Garden", "Letters", "Bridge", "Almanac", "Tides", "Cartographer")
STARS = ("One", "Two", "Three", "Four", "Five")
NOTE = (
    "Simulated data. The shop, books, prices and faults were invented for this demo, "
    "then crawled by the real pipeline."
)


def shop(rng: random.Random) -> dict[str, dict]:
    names = [f"The {a} {b}" for a in FIRST for b in SECOND]
    names += [f"{a} and {b}" for a in FIRST for b in SECOND if a != b]
    rng.shuffle(names)
    return {
        f"{name.lower().replace(' ', '-')}_{n}": {
            "title": name,
            "category": CATEGORIES[n % len(CATEGORIES)],
            "pence": rng.randrange(500, 6000),
            "stars": rng.choice(STARS),
        }
        for n, name in enumerate(names)
    }


def reprice(books: dict[str, dict], day: date, rng: random.Random) -> None:
    sale_starts, sale_ends = date(2026, 11, 27), date(2026, 12, 1)
    for item in books.values():
        if day == sale_starts and rng.random() < 0.2:
            item["full"] = item["pence"]
            item["pence"] = round(item["pence"] * rng.uniform(0.6, 0.85))
        elif day == sale_ends and "full" in item:
            item["pence"] = item.pop("full")
        elif "full" not in item and rng.random() < 0.03:
            item["pence"] = max(199, round(item["pence"] * rng.uniform(0.82, 1.2)))


def publish(site: FakeSite, books: dict[str, dict], categories=CATEGORIES, scale=1) -> None:
    links = "".join(
        f'<li><a href="/catalogue/category/{c}/1.html">{c}</a></li>' for c in categories
    )
    site.pages["/"] = f'<ul class="nav nav-list"><li><ul>{links}</ul></li></ul>'
    for category in categories:
        chosen = [(slug, b) for slug, b in books.items() if b["category"] == category]
        pages = [chosen[i : i + 10] for i in range(0, len(chosen), 10)]
        for number, rows in enumerate(pages, 1):
            html = "".join(
                book(slug, b["title"], f"£{b['pence'] * scale / 100:,.2f}", b["stars"])
                for slug, b in rows
            )
            more = NEXT.format(f"{number + 1}.html") if number < len(pages) else ""
            site.pages[f"/catalogue/category/{category}/{number}.html"] = html + more


def main() -> None:
    logging.disable()
    rng, site = random.Random(7), FakeSite()
    books = shop(rng)
    for page in range(1, 6):
        more = NEXT.format(f"/quotes/page/{page + 1}/") if page < 5 else ""
        quotes = "".join(quote(f"Saying {page}-{n}", f"Author {n}", "demo") for n in range(10))
        site.pages["/quotes/" if page == 1 else f"/quotes/page/{page}/"] = quotes + more
    config = Config(
        http=HttpConfig(requests_per_second=10_000, backoff_base_s=0),
        sources={"books": {"url": site.url + "/"}, "quotes": {"url": site.url + "/quotes/"}},
    )
    with Database() as db, tempfile.TemporaryDirectory() as folder:
        if db.query("SHOW TABLES"):
            raise SystemExit("The database is not empty. Run this with scripts/test_mysql.sh.")
        db.migrate(ROOT / "schema")
        archive = Archive(Path(folder))
        for back in range(DAYS - 1, -1, -1):
            day = LAST_DAY - timedelta(back)
            reprice(books, day, rng)
            publish(site, books)
            now = datetime(day.year, day.month, day.day, 6, 15, tzinfo=UTC)
            if day in (date(2026, 12, 12), date(2026, 12, 13)):
                continue  # cron was off
            if day == date(2026, 12, 5):
                publish(site, books, CATEGORIES[:4])  # the shop loses two categories
            if day == date(2026, 12, 9):
                publish(site, books, scale=100)  # prices shown in pence by mistake
            if day == date(2026, 12, 17):
                site.faults["/catalogue/category/History/2.html"] = [(404, {})]
            if day == date(2026, 12, 3):
                site.faults["/quotes/page/4/"] = [(404, {})]
            for name in config.sources:
                report = run_source(name, config, Fetcher(config.http), db, archive, now=now)
            if day == date(2026, 12, 17):
                replay_source(name, config, archive, report.archived_as, db)
        db.query("UPDATE book SET url = REPLACE(url, %s, 'https://shop.example')", (site.url,))
        now = datetime(LAST_DAY.year, LAST_DAY.month, LAST_DAY.day, 8, 5, tzinfo=UTC)
        page = render(gather(db, list(config.sources), now, DAYS, timedelta(hours=26)), NOTE)
    site.close()
    output = ROOT / "docs" / "demo-report.html"
    output.write_text(page, encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()

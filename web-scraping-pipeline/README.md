# 🕸 Web Scraping Data Pipeline

A fault-tolerant ETL pipeline: polite scraping of several sources, a raw page archive that can be replayed, cleaning and validation, checks against earlier runs, and idempotent loading into MySQL.

**Role focus:** Data Engineer · **Stack:** Python, BeautifulSoup, MySQL 8.4, Pydantic, Jinja2, pytest + Hypothesis, cron, GitHub Actions

```mermaid
flowchart LR
  W[Websites] --> F[Fetcher: robots, rate limit, retries] --> X[Extract: BeautifulSoup]
  F <-->|only changed pages| Z[(Raw archive)]
  Z -->|replay| X
  X --> C[Clean] --> V{Validate records}
  V -->|invalid| Q[(Quarantine + reason)]
  V -->|valid| G{Check the whole run}
  G -->|normal| L[(MySQL)]
  G -->|suspicious| N[Load nothing]
  L --> A[Analytics SQL + HTML report]
  R[cron] --> F
```

Design decisions are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Features

- **Fetching:** exponential back-off with full jitter, `Retry-After`, per-host rate limits, robots.txt and crawl delay, size limits. Redirects must stay on the site and obey robots.txt.
- **Raw archive:** every page is kept, compressed and stored once per version. Pages with an `ETag` or `Last-Modified` are downloaded again only if they changed.
- **Replay:** after a parser fix, `harvest replay` parses archived crawls again and corrects past days, without visiting the site.
- **Extraction:** stops on page loops, stays on one site, survives single bad pages, and detects a changed layout instead of loading nothing quietly.
- **Cleaning:** exact prices in pence, Unicode and whitespace repair, duplicate removal. Ambiguous values are rejected, not guessed.
- **Loading:** one transaction per source, upserts, daily price history, and a run log.
- **Quality checks:** a run loads nothing if over 20% of records are invalid, if it is 30% smaller than usual, or if the typical price moved by 25%. Someone can accept a real change with `--accept`, and that is recorded.
- **Delisting:** books that leave the site drop out of `current_book` but keep their history. Only a complete run with no rejects can delist.
- **Report:** `harvest report` writes one HTML file showing recent crawls and price moves.
- **Operations:** cron script, a MySQL lock so runs never overlap, and `harvest status`, which notices failed runs and jobs that silently stopped.

## Measured on a live run (25 December 2026)

From [books.toscrape.com](https://books.toscrape.com) and [quotes.toscrape.com](https://quotes.toscrape.com), which exist for scraping practice:

| | Books | Quotes |
|---|---:|---:|
| Pages | 81 | 10 |
| Records loaded | 1,000 | 100 |
| Rejected | 0 | 0 |
| Pages downloaded by a second crawl | 0 | 10 |

A crawl of both took 46 seconds at 2 requests per second. The second was no quicker, because asking whether a page changed still counts towards the rate limit. It did save downloading 3.2 MB of HTML (before compression) from the books site. The quotes site sends no `ETag`, so its pages are always downloaded.

Replaying the books crawl from the archive took 1 second. The archive of both sites is 600 KB.

An earlier run rejected one book whose ID was longer than its column. The quarantine table showed why, and the column was widened.

## Report

![Report showing the records loaded each day, the runs that need explaining, and how many prices rose and dropped each day](docs/demo-report.png)

This one uses simulated data, because the practice sites never change their prices. An invented shop was crawled by the real pipeline for 30 simulated days, with a sale, two bad days that the checks blocked, a missing page and two days without cron. To rebuild it, run `scripts/test_mysql.sh .venv/bin/python scripts/demo_report.py`. The page itself is [docs/demo-report.html](docs/demo-report.html).

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
```
```bash
.venv/bin/harvest run --dry-run
```

With a database:

```bash
export HARVEST_MYSQL_URL='mysql://user:password@localhost:3306/harvest'
```
```bash
.venv/bin/harvest migrate
```
```bash
.venv/bin/harvest --verbose run
```

Run `harvest migrate` again after upgrading from 1.0. It keeps existing data.

Parse the latest archived crawl again, or every one of them:

```bash
.venv/bin/harvest replay books
```
```bash
.venv/bin/harvest replay books --all
```

If a check blocked a run and the change is real, load that same crawl anyway:

```bash
.venv/bin/harvest replay books --accept volume_drop
```

See whether the data is fresh. The exit code is 2 if any source needs attention:

```bash
.venv/bin/harvest status
```

Write `report.html`, covering the last 30 days:

```bash
.venv/bin/harvest report
```

To schedule it, see [scripts/crontab.example](scripts/crontab.example). Example queries are in [schema/analytics.sql](schema/analytics.sql).

## Tests

145 tests against a local website with injected faults and a real MySQL server:

```bash
scripts/test_mysql.sh
```

This starts a throwaway MySQL server and deletes it afterwards. Plain `pytest` skips the database tests. CI runs everything against MySQL 8.4.

## License

MIT

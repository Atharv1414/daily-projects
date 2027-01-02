# Architecture

| Module | Job |
|---|---|
| `http.py` | Fetch politely, retry, and ask only for changed pages |
| `archive.py` | Keep every page, and serve an old crawl again |
| `extract.py` | HTML to raw records, one class per source |
| `clean.py` | Raw to validated records, or a rejection with reasons |
| `quality.py` | Compare the whole run with earlier ones |
| `db.py` | Migrations, run log, quarantine, upserts |
| `health.py` | Decide whether a source is fresh |
| `report.py` | Write recent crawls and price moves as one HTML file |
| `pipeline.py` | Order the steps and decide succeeded, partial or failed |

## Failure handling

| Failure | Response |
|---|---|
| Timeout, dropped connection, 408, 425, 429, 5xx | Retry up to 5 times |
| 404 or other permanent status | Skip the page, mark the run partial |
| `Retry-After` over 2 minutes | Give up on that page |
| Redirect to another site, or to a page already read | Skip the page, mark the run partial |
| Page layout changed | Stop the source, keep what was read, mark it partial or failed |
| Invalid record | Quarantine the raw record with its reasons |
| Over 20% invalid | Load nothing |
| 30% fewer records than the median of the last 7 complete runs | Load nothing |
| Median price change over 25% since the last earlier day | Load nothing |
| Archived page missing or damaged | Download it again. In a replay, skip the page |
| Database error | Roll back the whole load |
| Process killed | The next run marks the old one failed. Its archive stays `.partial` and is never replayed |
| Cron stopped running | `harvest status` reports `stale` after 26 hours |
| Overlapping cron run | Second run exits quietly |

## Raw archive

Page bodies are named by their SHA-256, so a page that never changes is stored once however often it is crawled. Each crawl has a manifest listing the pages it asked for. Failed pages are listed too, so replaying an incomplete crawl gives an incomplete run, which cannot delist anything.

A page is only requested conditionally if its archived copy still matches its hash. A `304` saves the download, but the day's price is still recorded.

## Replay

A replay loads data under the day it was crawled, not today. It corrects that day's prices, but leaves titles, ratings and tags alone if a later crawl has seen the same item. Every replay has its own row in `pipeline_run`, with `kind = 'replay'`.

## Checks on a whole run

These catch runs where every record is valid but the result is wrong, such as a category that vanished or prices shown in another currency. Medians are used so that one odd run, or a few real price changes, do not matter. Partial runs skip the size check, because they are expected to be short. Accepting a smaller size makes it the baseline for later runs.

## Report

The page is a single file with no outside requests, so it can be emailed or opened from disk. Titles and error messages come from other people's websites, so the template escapes everything, and only `http` and `https` addresses become links. Charts are plain HTML boxes that work without JavaScript, which only adds hover and arrow keys. Every value is also in a table.

Each day shows its last crawl, as left by its latest replay. Days without a crawl are left empty, so a cron job that stopped is easy to see. Price moves are ranked by ratio, because a 30% cut takes a 43% rise to undo and the two should count the same.

## Schema

`category` 1–n `book` 1–n `book_price`, `author` 1–n `quote` n–n `tag`, and `pipeline_run` 1–n `rejected_record` and `quality_check`. Third normal form. `(book_id, observed_on)` is the price key, so a re-run corrects today's row. Constraints repeat the Python rules, so no other writer can break them. `ix_price_day` covers price-by-day queries.

Whether a book is listed is not stored. The `book_status` view works it out from the last day the book was seen, so replays cannot leave it wrong.

## Limits

- Pages are fetched one at a time on purpose, to be polite.
- JavaScript-rendered sites are not supported.
- MySQL commits each DDL statement on its own, so a migration that fails part-way needs fixing by hand.
- One record that is always rejected stops all delisting until it is fixed.
- Delisting works by day. A book that vanishes between two runs on one day is delisted the next day.
- The archive is never pruned. Unchanged pages cost almost nothing, but a site that changes daily will need a clean-up job.

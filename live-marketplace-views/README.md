# ⚡ Live Marketplace Views

Sales figures that are right now, not last night. When an order, a refund or a correction arrives, this engine works out **how it changes each figure** and applies only that, instead of calculating everything again. It keeps seven connected views of an online marketplace up to date in milliseconds, survives a power cut without losing or repeating anything, and is checked against DuckDB, which calculates the same views from the beginning.

Quayside, the marketplace for makers, is fictional and all data is generated.

## 🏛 Architecture

```mermaid
flowchart LR
    E[Orders, refunds,<br/>listings, sellers] --> L[(Event log)]
    L --> T[Tables<br/>newest version wins]
    T -- "+1 / −1 rows" --> G[Shared operators<br/>filter, join, group,<br/>distinct, top 3]
    G -- "+1 / −1 lines" --> V[(Views, position in<br/>the log, refused events<br/>one transaction)]
    V --> S[Screens<br/>read, or follow changes]
    G -. state now and then .-> P[(Snapshot)]
    T --> D[DuckDB<br/>same views as SQL] --> Q{Same?}
    V --> Q
```

How each operator works, crash recovery, and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** Python (standard library for the engine), SQLite, DuckDB as the check, pytest + Hypothesis

## 🧩 The problem

A marketplace wants its seller scorecards and best-seller lists live. The usual ways hurt:

* **Recalculate every few minutes.** The figures are always late, and the cost grows with history, even if one order came in.
* **Add things up as they arrive.** Quick, until something is taken back. A refund arrives nine weeks later, an order is cancelled, a listing moves to another category, and the running total is wrong for good.

The difficult part is removal. If the best seller is refunded, who is second? If the highest price is withdrawn, what is the highest now?

This engine treats a table and a change as the same kind of thing: rows with a weight, +1 to add and −1 to take away (a *Z-set*, the idea behind DBSP and Materialize). Every operator turns a change of its input into a change of its output, so corrections need no special handling.

## ✨ Features

* **Views written once**, in a small Python builder, with two meanings: operators for the engine and SQL for the check
* **Joins, left joins, sum, count, min, max, distinct and top-N per group**, all of which accept removals
* **Shared work**: six of the seven views use the same join of orders, listings, sellers and refunds, which exists once
* **Untidy events**: repeats, late versions, deletions and refunds that arrive before their order. Events that make no sense are set aside with a reason
* **All views change together**, in one transaction, so two screens never show two totals
* **Crash safety** with nothing lost or repeated, tested by pulling the plug at random until the history is through
* **Change feed**: exactly which lines of which view changed, for screens that should update themselves
* **New or changed views** are filled from the log when the engine starts

## 🚀 Quick start

```bash
pip install -e ".[dev]"
live-views demo       # the story below, in a temporary folder
live-views bench
live-views explain    # what each operator read, sent on and remembers

# or with a database of your own
live-views generate --lines 5000 > events.jsonl
live-views run shop.db events.jsonl
```

A view reads from top to bottom:

```python
sales.group_by("category", "listing_id", "title", net=total("net"), sales=count()).top(
    3, per=["category"], by={"net": "desc"}
)
```

## 📟 Example output

From `live-views demo`:

```text
Log: 42,124 events, 412 sent twice and ignored

The power goes in batch 25, after its changes are written, before they are saved
  back at event 24,205, 4,000 events replayed in memory
  finished: 92 events were out of date, 30 refused, for example: unit_pence should be int, got '12.50'

One late refund arrives, for a sale on the first day
  6 lines changed in 0.2 ms
  - daily_sales: 2026-01-01, Midlands, 17, 196543, 0, 196543
  + daily_sales: 2026-01-01, Midlands, 17, 196543, 100, 196443
  - seller_scorecard: 1, Birch Bench 1, 2810, 28007975, 848669, 27159306, 3257948, 303
  + seller_scorecard: 1, Birch Bench 1, 2810, 28007975, 848769, 27159206, 3257936, 303
  - category_leaders: lighting, 3, Driftwood lamp no. 3, 2752385, 298, 1
  + category_leaders: lighting, 3, Driftwood lamp no. 3, 2752285, 298, 1

The same views, calculated from the beginning by DuckDB
  daily_sales                2,158 rows   same
  seller_scorecard             129 rows   same
  refund_watchlist              14 rows   same
  category_leaders              21 rows   same
  daily_buyers                 360 rows   same
  category_prices                7 rows   same
  sellers_without_sales          4 rows   same
```

A refund of £1 changed three lines in three views. The other four views were not touched.

## ⏱ Speed, and where it loses

`live-views bench` on an Apple M2: bringing all seven views up to date in memory, with 322,000 events of history. DuckDB calculates them from the beginning in 78 ms. That is a hard opponent: it is compiled, uses every core, and the time to load the tables into it is not counted.

| What arrives | Time | Against DuckDB |
|---|---|---|
| 1 event | 0.12 ms | 641 times faster |
| 10 events | 0.50 ms | 155 times faster |
| 100 events | 3.4 ms | 23 times faster |
| 1,000 events | 25 ms | 3 times faster |
| 10,000 events | 168 ms | **2.2 times slower** |
| New commission for the largest seller | 146 ms | **1.9 times slower** |

The time follows the size of the change, not the size of the history:

| History | 100 events | DuckDB from the beginning |
|---|---|---|
| 32,000 events | 3.0 ms | 23 ms |
| 322,000 events | 3.4 ms | 78 ms |
| 744,000 events | 3.8 ms | 88 ms |

**When to use which.** With a steady trickle, change the views. With a few thousand events or more at once, calculate again. One small event can also be expensive: a new commission rate touches every sale the seller ever made. The price of speed is memory: the operators remember 789,000 rows here, and the whole benchmark process peaks at 0.87 GB.

## 🏗 Project structure

```text
src/live_marketplace_views/
    zset.py          rows with weights
    expressions.py   column expressions, in Python and in SQL, with SQL's NULL
    plan.py          view definitions
    operators.py     one incremental operator per kind of plan
    circuit.py       many views as one graph
    tables.py        event checks, newest version wins
    store.py         SQLite: log, views, change feed, snapshot
    engine.py        batches, transactions, recovery
    marketplace.py   the tables and the seven views
    generator.py     an untidy year of events
    oracle.py        the same views in DuckDB
    bench.py, cli.py
tests/
```

## 🎯 Skills demonstrated

* **Stream processing internals**: incremental joins and aggregates with retractions, the core of tools such as Flink, Materialize and dbt incremental models
* **Exactly-once results**: atomic output and position, snapshots, deterministic replay
* **Data quality**: versions, idempotent intake, a list of refused events with reasons
* **Correctness by comparison**: 14 view shapes on random histories against an independent SQL engine. It found that Python and SQL round negative divisions differently
* **Honest measurement**: a strong baseline, and the point where it wins

## 🧪 Running tests

```bash
pytest -q        # 61 tests, about 10 seconds
ruff check . && ruff format --check .
```

## 📄 License

MIT

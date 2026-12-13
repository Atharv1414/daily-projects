# 🧩 Tidemark Market: Partition-Aware Asset Orchestrator

A small orchestration engine, written from scratch, that builds data as **partitioned assets**. It runs the seller-payout pipeline of Tidemark Market, a fictional UK online marketplace for independent makers, on DuckDB. Each partition of each asset records which versions of its inputs it was built from. When a landing file changes, a late return arrives or code changes, the engine works out exactly which partitions are stale and rebuilds only those. It also stops propagation as soon as a rebuilt partition comes out identical (**early cutoff**). After a new day lands, that cuts the work from **255 steps to 120**. After a code change that does not change the output, it re-runs only the changed asset (**61 of 125**).

![Partitions recomputed with and without early cutoff](docs/recompute_by_phase.png)

## 🏛 Architecture

```mermaid
flowchart LR
    L[(landing zone<br/>orders .jsonl · returns .csv<br/>catalogue .parquet · fx .json)] --> B[bronze_*<br/>source assets,<br/>file fingerprints]
    B --> S[silver_order_lines<br/>dim_product SCD2]
    S --> G[order_lines_gbp<br/>returns_by_order_date<br/>seller_daily_sales]
    G --> M[seller_monthly_statements<br/>gmv_rolling_7d<br/>marketplace_kpis]
    C[(catalog.db<br/>versions, runs, checks)] <--> E{engine:<br/>status → plan → execute}
    E --> B & S & G & M
```

The engine is generic (`engine/`: partitions, assets, catalog, staleness, planner, executor, automation, lineage), and the marketplace pipeline (`pipeline/`) is declared on top of it. The full asset graph, the trade-offs and the limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** Python 3.11+, DuckDB (SQL transforms, JSON/CSV/Parquet readers, `QUALIFY`, `DISTINCT ON`, `UNNEST WITH ORDINALITY`), SQLite (run catalog, WAL), `concurrent.futures`, pytest + Hypothesis

## 🧩 The problem

Tidemark pays its sellers monthly, net of refunds and commission. The data never sits still:

- **Order updates and cancellations land up to 2 days late**, in later files.
- **Returns arrive up to 30 days after the order**, and change that order date's refunds, payout and statements.
- **The treasury FX file is month-to-date**, so it is rewritten every day.
- **The catalogue is a full daily snapshot**, although commission rates change on only a few days.
- **Files get re-delivered**, as with 12 November, when one seller's prices were keyed 10× too high.

A cron job that rebuilds "the last 30 days" every night does far too much work, and still misses a return for day 31. A job-level DAG cannot tell that one late return only touches one order date. The question is: **after any change, what exactly must be rebuilt, and what can be proven unchanged?**

## ✨ Features

**Engine**
- **Partitions** (daily, monthly, unpartitioned) that grow with the clock, and **mappings** between them: same day, all, days-of-month, month-of-day, and windows such as `DayWindow(forward=30)` for late returns or `DayWindow(back=6)` for a trailing week.
- **Data versions**: source partitions are fingerprinted by file hash, and derived partitions by a content hash of their stored rows. Each materialisation records the exact input versions it read.
- **Staleness with reasons**: `missing`, `code_changed`, `source_changed`, `upstream_changed` and conditional `upstream_stale`. A missing source file makes a partition and everything that reads it *unavailable* rather than wrong.
- **Planner**: target selection (`asset`, `asset+`, `+asset`, date ranges, `--force`), the stale upstream closure, and conditional steps.
- **Executor**: thread pool, dependency ordering, **named concurrency pools** (DuckDB writer = 1), exponential-backoff **retries**, skipping of dependants on failure, resume on rerun, and **blocking or warning data-quality checks**.
- **Early cutoff**: a conditional step is re-checked just before it runs, and skipped if its inputs came back byte-identical.
- **Declarative scheduling** (`tick`: build whatever is stale in a lookback window), **freshness policies** (yesterday's sales by 06:00) and **Mermaid lineage**.
- **SQLite catalog**: each step outcome and the new current version are written in one transaction.

**Pipeline** (12 assets, all SQL in DuckDB)
- Bronze loads from JSON Lines, CSV, Parquet and nested JSON maps, using idempotent partition overwrite (delete and insert in one transaction).
- Silver: duplicate events dropped, the latest event per order wins, nested order lines unnested. The product dimension is **SCD Type 2** built from daily snapshots.
- Gold: GBP conversion at the order date's rate, **point-in-time commission** from the SCD2 dimension, and returns validated with **quarantine** (cancelled orders, or more units returned than bought). There are also seller daily sales, monthly statements reconciled to daily, a 7-day rolling GMV and board KPIs.

## 🚀 Quick start

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/tidemark generate --until 2026-11-29     # land 60 days of simulated files into ./data
.venv/bin/tidemark materialise                     # backfill everything (about 4 s)
.venv/bin/tidemark generate --until 2026-11-30     # a new day lands
.venv/bin/tidemark status                          # what is stale, and why
.venv/bin/tidemark tick                            # build exactly that
.venv/bin/tidemark demo                            # the whole scenario, with and without early cutoff
```

Other commands: `plan`, `materialise --select seller_daily_sales+ --partitions 2026-11-01..2026-11-30 --force --dry-run`, `freshness --now ...`, `lineage --status`, `correct-glitch` and `query "select ..."`.

## 📟 Example output

`tidemark status` straight after 30 November lands (real output):

```text
as of 2026-12-01 (partitions are complete days before this date)
asset                        parts  fresh  stale  reasons
bronze_orders                   61     60      1  missing 1
bronze_returns                  61     60      1  missing 1
bronze_catalogue                61     60      1  missing 1
bronze_fx                        2      1      1  source_changed 1
silver_order_lines              61     58      3  upstream_stale 3, upstream_changed 2, missing 1
dim_product                      1      0      1  upstream_changed 1, upstream_stale 1
order_lines_gbp                 61      0     61  upstream_stale 61, missing 1
returns_by_order_date           61      0     61  upstream_stale 61, upstream_changed 30, missing 1
seller_daily_sales              61      0     61  upstream_stale 61, missing 1
seller_monthly_statements        2      0      2  upstream_stale 2, upstream_changed 1
gmv_rolling_7d                  61      0     61  upstream_stale 61, missing 1
marketplace_kpis                 1      0      1  upstream_changed 1, upstream_stale 1
```

It reads as follows. The new day's three files are `missing`. The November FX file grew (`source_changed`). Silver for the 28th and 29th must be rebuilt because the new orders file can hold late events for them. The 30 return windows that now include the 30th are `upstream_changed`. Everything else is only *possibly* stale (`upstream_stale`); the catalogue snapshot alone touches every order line through `dim_product`.

`tidemark freshness --now 2026-12-01T07:00:00+00:00` reports `LATE seller_daily_sales[2026-11-30] never built, due 2026-12-01 06:00`.

`tidemark demo` (step counts are deterministic; seconds vary run to run):

```text
                        with early cutoff           |        without
phase              planned    ran  cut off   secs   |  planned    ran   secs
----------------------------------------------------------------------------
backfill               486    486        0   4.03   |      486    486   4.20
new day                255    120      135   1.46   |      255    255   2.30
late correction         24     16        8   0.22   |       24     24   0.25
code change            125     61       64   1.38   |      125    125   0.70
no-op tick               0      0        0   0.07   |        0      0   0.06
```

- **New day:** the catalogue snapshot was identical, so `dim_product`'s content hash did not change, and 61 order-line partitions (plus everything below them) were cut off.
- **Late correction:** re-delivering 12 November rebuilt that file's three silver days and their dependants only.
- **Code change** (`seller_daily_sales` version bumped, same logic): 61 partitions re-ran and every one came out identical, so nothing downstream ran.
- The code-change timings in the table are noise from run order on a busy laptop. In an isolated A/B run of that phase, early cutoff took 0.73 s against 0.85 s without.

Board KPIs from `marketplace_kpis` (`tidemark query`):

```text
2026-10 | 2690541.35 | 2528927.66 | 259264.64 | 0.1025 | 0.0601 | 400 | jewellery
2026-11 | 3502689.69 | 3365453.96 | 343560.92 | 0.1021 | 0.0392 | 400 | jewellery
```

The columns are month, GMV £, net £, commission £, take rate, return rate, active sellers and top category. November's lower return rate is immaturity: those orders still have up to 30 days of returns to come, which is exactly why the returns window exists. Over the 61 days the pipeline processed 141,459 raw order events (with re-sends and late updates) into 175,339 order lines, and quarantined 263 invalid returns: 196 on cancelled orders and 67 for more units than were bought.

## 🏗 Project structure

```text
src/marketplace_asset_orchestrator/
  engine/
    partitions.py   daily/monthly/unpartitioned + mappings (window, days-of-month, ...)
    assets.py       AssetDef, AssetGraph (topo order, cycle detection, selection), checks
    catalog.py      SQLite catalog: runs, materialisations, current versions, check results
    status.py       data versions and staleness reasons
    planner.py      stale-closure planning with conditional steps
    executor.py     threaded execution, pools, retries, early cutoff, skip-on-failure
    automation.py   tick (declarative scheduling) and freshness policies
    lineage.py      Mermaid lineage, optionally coloured by staleness
  pipeline/
    sources.py      seeded landing-zone simulator (late events, returns, glitch, FX file)
    warehouse.py    DuckDB schema, transactional partition writes, content hashing
    assets.py       the 12 Tidemark assets (SQL)
  project.py        wires graph + catalog + warehouse + landing
  demo.py, cli.py   scenario and `tidemark` command line
tests/              39 tests (engine, partitions with Hypothesis, pipeline end to end, CLI)
scripts/make_chart.py
```

## 🎯 Skills demonstrated

- **Incremental processing done properly:** partition-level lineage, late-arriving data windows, re-deliveries, and code-change invalidation. Work avoided is measured, not just claimed.
- **Orchestration internals:** topological planning, dependency-aware parallel execution, concurrency pools, retries with backoff, failure isolation and resume, and declarative scheduling with freshness SLAs.
- **Idempotency and correctness:** transactional partition overwrites, an atomic catalog write per step, and content hashes that prove a forced rebuild is identical.
- **Data modelling in SQL:** deduplication of re-sent events, latest-event-wins, nested JSON unnesting, SCD2 from snapshots, point-in-time joins, quarantine, and reconciliation checks between grains.
- **Testing:** 39 tests, including Hypothesis property tests on partition mappings, executor concurrency and ordering probes, and end-to-end pipeline scenarios on generated data.

## 🧪 Running tests

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest -q
```

## 📄 License

MIT. Tidemark Market, its sellers and its data are fictional and simulated.

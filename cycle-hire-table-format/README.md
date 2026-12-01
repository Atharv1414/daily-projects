# 🚲 Cycle Hire Table Format

[![CI](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Apache Arrow](https://img.shields.io/badge/Apache%20Arrow-Parquet-0E3A5B)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL-FFF000?logo=duckdb&logoColor=black)
![Tests](https://img.shields.io/badge/tests-66%20passed-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-98%25-brightgreen)

An Iceberg-style **ACID table format on Parquet**, built for a city cycle-hire scheme's trip data. Docking stations report trips every hour, so the table gets hundreds of small commits a week from several writers at once. It also has to absorb corrected re-deliveries, take on new columns, and honour GDPR erasure requests. A folder of Parquet files can't do that safely: readers see half-written batches, two writers overwrite each other, a rename breaks every old file, and a "deleted" member's trips stay on disk. This project adds a metadata layer that makes those operations safe. Every change is an atomic snapshot committed with optimistic concurrency. Reads are consistent and can time-travel. Columns are tracked by id, so schema changes need no rewrite. Partition and min/max statistics prune files. Compaction, snapshot expiry and orphan cleanup keep the table healthy. A seeded scenario then runs eight days of trips through all of it and checks every guarantee.

**Role focus:** Data Engineer · **Stack:** Python 3.10+, PyArrow / Parquet, DuckDB, pytest, ruff

## 🎯 Skills demonstrated

- **Lakehouse table-format internals**: snapshots, manifests, metadata versioning and time travel, the ideas behind Apache Iceberg and Delta Lake.
- **Concurrency control**: optimistic commits with an atomic compare-and-swap (`os.link`), retry with backoff, and per-operation conflict validation (serializable deletes and overwrites).
- **Schema evolution**: stable field ids, so a rename or an added column is a metadata-only change, and old files are read correctly under both old and new schemas.
- **Query performance**: partition pruning plus per-file min/max statistics. A one-hour query reads 2 of 124 files, and a full scan proves the result is identical.
- **Data operations**: idempotent partition overwrite for re-deliveries, small-file compaction, rollback of a bad batch, snapshot expiry and orphan-file cleanup.
- **Data governance**: GDPR erasure with copy-on-write deletes, proven final by scanning every Parquet file on disk after expiry.

## ✨ Features

| Capability | API | Notes |
|---|---|---|
| Atomic append | `table.append(arrow_table)` | Never conflicts; safe from many writers at once |
| Idempotent backfill | `table.overwrite_partitions(data)` | Replaces exactly the days in `data`; fails if those days changed concurrently |
| Row-level delete | `table.delete_where("member_id = M00147")` | Copy-on-write; rewrites only files that contain matches |
| Filtered reads | `table.scan(where).to_arrow()` | Partition + min/max pruning, then the exact filter |
| Time travel | `table.read(snapshot_id=…)` / `as_of_ms=…` | Reads history with the schema in force at the time |
| Schema evolution | `add_column`, `rename_column` | Metadata-only; columns are matched by field id |
| Rollback | `table.rollback_to(snapshot_id)` | Undoes a bad batch without deleting history |
| Compaction | `maintenance.compact(table)` | Bin-packs small files; concurrent appends are kept |
| Expiry and cleanup | `expire_snapshots`, `remove_orphan_files` | Physically removes unreferenced files |
| SQL | `cycle-hire-table query <table> "<SQL>"` | DuckDB over the planned scan |

## 🏛 Architecture

```mermaid
flowchart LR
    G[Seeded trip generator<br/>hourly docking batches] -->|append ×4 writers| W[Writer]
    W -->|1. write Parquet| D[(data/started_date=…/*.parquet)]
    W -->|2. manifest + metadata| M[(metadata/vN.metadata.json<br/>snap-N.manifest.json)]
    W -. "3. os.link vN+1<br/>(loser re-validates & retries)" .-> M
    M --> P[Scan planner<br/>snapshot · schema by field id<br/>partition + min/max pruning]
    D --> P
    P --> A[Arrow table] --> Q[DuckDB SQL]
    C[Maintenance<br/>compact · expire · orphans · rollback] --> M
    C --> D
```

How it works is set out in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): the commit protocol as a sequence diagram, the conflict rules for each operation, how reads resolve schemas, seven design decisions with the alternatives considered, and the limitations.

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/cycle-hire-table-format
pip install -e .
cycle-hire-table demo          # 11-step scenario with 16 checks, about 5 seconds
```

```python
from cycle_hire_table import Table

table = Table.load("build/demo/trips")
plan = table.scan("started_at >= 2026-11-05T08:00:00 AND started_at < 2026-11-05T09:00:00")
print(plan.files_scanned, "of", plan.total_files, "files")
rush_hour = plan.to_arrow()  # a pyarrow.Table
```

## 📟 Example output

Real output of `cycle-hire-table demo` (seed 42). The retry count in step 7 depends on thread scheduling; everything else is deterministic.

```text
[1] Hourly micro-batch ingestion (days 1-5, schema v0)
    120 hourly batches -> 120 commits, 124 data files, 6,746 rows
    average file: 54 rows (target 2,000)
    PASS  every delivered row is readable
[2] Time-window query: partition + min/max pruning
    WHERE started_at >= 2026-11-05T08:00:00 AND started_at < 2026-11-05T09:00:00
    124 files -> 99 pruned by partition, 23 by min/max stats -> 2 read (150 rows)
    PASS  pruned scan returns exactly the rows a full scan does
[3] Small-file compaction
    124 small files in 5 partitions -> 5 files (6,746 rows rewritten)
    same window query now reads 1 file(s) of 5
    PASS  content identical before and after (row count + hash)
[4] Corrected re-delivery of 2026-11-04 (dock clocks ran an hour fast)
    fares on 2026-11-04: £1,543.55 as first delivered -> £1,144.25 corrected (£399.30 over-charge removed)
    PASS  re-running the overwrite changes nothing (idempotent)
    PASS  corrected day matches the source exactly
[5] Schema evolution without rewriting data
    schema v2: trip_id, bike_id, member_id, start_station, end_station, started_at, ended_at, duration_seconds, fare_gbp, bike_type
     (not recorded):  6,746 trips, avg 14.7 min
            classic:  1,400 trips, avg 16.1 min
              ebike:    609 trips, avg 12.4 min
    PASS  old files read under new column name
    PASS  old rows have null bike_type
    PASS  no existing data file was rewritten
[6] Replayed batch detected and rolled back
    replay added 4 duplicate trip(s); rolled back to snapshot 172
    PASS  no duplicates after rollback
[7] Four concurrent writers append day 8
    25 batches committed by 4 writers; 26 commit race(s) lost and retried
    PASS  every concurrent append landed exactly once
[8] GDPR erasure races compaction
    first attempt rejected: 3 file(s) to rewrite were replaced by another commit
    erased 12 trip(s) for M00147 in snapshot 200
    PASS  conflicting commit was rejected, not merged blindly
    PASS  member has no rows in the current snapshot
[9] Time travel, then snapshot expiry makes the erasure final
    snapshot 198 still shows 12 trip(s) for M00147; 28 row(s) remain in Parquet files on disk
    expired 199 snapshots, deleted 209 data files and 199 manifests; rows on disk now: 0
    PASS  time travel saw the pre-erasure rows
    PASS  after expiry the rows are physically gone
[10] Orphan cleanup after a crashed writer
    removed 1 uncommitted file(s)
    PASS  orphans removed, table unchanged
[11] Final reconciliation against the generated source
    10,031 rows in 8 files; 1 snapshot(s) retained; metadata version 205
    PASS  row count and content hash match the source

ALL CHECKS PASSED (16 checks)
```

Ad-hoc SQL with pushdown (`init` loads 7 days in one snapshot):

```text
$ cycle-hire-table init build/cli --days 7
created build/cli with 8,755 trips in snapshot 1
$ cycle-hire-table query build/cli \
    "SELECT start_station, count(*) AS trips, round(avg(duration_s)/60,1) AS avg_min
     FROM trips GROUP BY 1 ORDER BY 2 DESC LIMIT 5" \
    --where "started_at >= 2026-11-04T07:00:00 AND started_at < 2026-11-04T10:00:00"
start_station          trips  avg_min
---------------------  -----  -------
Victoria Square North  12     24.8
Harbour Quay West      11     10.0
Old Town North         10     19.4
Victoria Square South  10     15.7
Mill Lane West         10     14.8

(snapshot 1: read 1 of 7 files; 6 pruned by partition, 0 by stats)
```

## 📊 Key results

- **98% of files skipped** on a one-hour query: 124 files → 2 read (99 pruned by partition, 23 by min/max stats), and the rows match a full scan exactly.
- **124 → 5 files** after compaction, with a content hash that is identical before and after. The same query then reads 1 file.
- **£399.30 of over-charged fares** removed by the corrected re-delivery of 4 November. Re-running it changes nothing (idempotent).
- **25 hourly batches from 4 concurrent writers** all landed exactly once, despite about 25 lost commit races that were retried.
- **GDPR erasure made final**: the first attempt is correctly rejected when compaction wins the race. After the retry, time travel still shows 12 trips; after expiry, 0 rows remain in any Parquet file on disk.
- **Final reconciliation**: 10,031 rows match the generated source by row count and content hash.

## 🧰 Commands

| Command | What it does |
|---|---|
| `cycle-hire-table demo [--workdir build/demo] [--seed 42]` | Run the full scenario with checks (exit code 1 if any check fails) |
| `cycle-hire-table init <table> [--days 7]` | Create a table and load synthetic trips |
| `cycle-hire-table query <table> "<SQL>" [--where …] [--snapshot N]` | DuckDB SQL over the table (as `trips`), with pushdown and time travel |
| `cycle-hire-table files <table> [--snapshot N]` | Files and rows per partition |
| `cycle-hire-table history <table>` | Snapshot log: operation, files added/removed, rows |
| `cycle-hire-table compact <table>` | Rewrite small files |
| `cycle-hire-table rollback <table> <snapshot>` | Make an earlier snapshot current |
| `cycle-hire-table expire <table> [--retain-last 5]` | Expire snapshots, then remove orphan files |

`python -m cycle_hire_table …` works the same way.

## 📁 Project structure

```text
cycle-hire-table-format/
├── src/cycle_hire_table/
│   ├── __init__.py        public API and version
│   ├── __main__.py        python -m entry point
│   ├── cli.py             argparse commands
│   ├── table.py           Table: commit protocol, writes, deletes, schema evolution, scans, rollback
│   ├── maintenance.py     compaction, snapshot expiry, orphan cleanup
│   ├── metadata.py        DataFile, Snapshot, TableMetadata (JSON on disk)
│   ├── schema.py          Field / Schema with stable ids; validation and evolution
│   ├── expressions.py     filters: parsing, partition + min/max pruning, exact masks
│   ├── datagen.py         seeded cycle-hire trips, hourly batches, dock-clock fault
│   ├── pipeline.py        the 11-step end-to-end scenario and its checks
│   └── errors.py          exception hierarchy
├── tests/                 66 pytest tests (98% coverage)
├── docs/ARCHITECTURE.md   design, commit protocol, trade-offs, limitations
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🛠 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                 # 66 tests, coverage report included
```

The tests cover the essentials:
- Pruned scans equal filtered full scans across many predicates.
- Six threads append at once with no lost or duplicated snapshot.
- Each conflict rule (overwrite vs append, delete vs matching append, compaction vs compaction).
- Exhausted retries clean up their files.
- Time travel uses the historical schema.
- Expiry deletes exactly the unreferenced files.
- Orphan cleanup never touches young files.

All data is synthetic and generated from a seed, so nothing is downloaded.

## 📄 License

MIT. See [LICENSE](LICENSE).

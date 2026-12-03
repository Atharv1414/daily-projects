# 📡 CDR Columnar Query Engine

A small analytical database engine in modern C++20, built for the call detail records (CDRs) of a fictional UK mobile network. It loads messy CSV exports from the billing mediation layer into dictionary-encoded columns, splits them into segments with zone maps, and answers a useful subset of SQL (filters, `GROUP BY`, `COUNT DISTINCT`, time functions, `ORDER BY`, `LIMIT`, `EXPLAIN`) with a vectorised, multi-threaded executor. A row-at-a-time reference interpreter is used as a test oracle: 200 randomly generated queries must give identical answers from both engines.

## 🏛 Architecture

```mermaid
flowchart LR
    CSV[CDR CSV export] --> R[CsvReader<br/>RFC 4180]
    R --> L[Loader<br/>type inference, reject report]
    L --> B[TableBuilder<br/>dictionary encoding]
    B --> S[(Segments<br/>65,536 rows + zone maps)]
    SQL[SQL text] --> P[Lexer + parser<br/>AST]
    P --> BD[Binder<br/>types, NOT push-down,<br/>constant folding]
    BD --> PR[Zone-map pruning<br/>skip / scan / prove]
    S --> PR
    PR --> X[Morsel-parallel executor<br/>selection vectors]
    X --> A[Aggregation<br/>single / dense array / hash]
    A --> O[Sort + limit<br/>table, CSV, JSON]
    BD -. same AST .-> N[Naive interpreter<br/>test oracle + baseline]
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer / Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, `std::jthread`, clang-format; no third-party runtime dependencies.

## 🧩 The problem

A mobile operator's network and revenue-assurance teams ask the same kinds of question of CDR exports every day: *which regions drop the most calls at evening peak, how much roaming data did we carry last week, which cells are saturated in the morning, how many records failed rating yesterday?* The exports are tens of millions of rows of CSV, arrive slightly out of order, contain mediation re-sends and the odd corrupt line, and are mostly read by a handful of columns at a time. Loading them into a row store and scanning every field of every row is wasteful; this engine shows how a columnar design answers those questions in milliseconds on a laptop, and what has to be done carefully (NULL semantics, type coercion, parallel merging) for the answers to be right.

## ✨ Features

- **Loader:** RFC 4180 CSV (quoted fields, doubled quotes, embedded commas and newlines, CRLF), schema inference that tolerates a rare corrupt value, explicit schemas, a reject report with line numbers, and a configurable maximum reject ratio. Bad rows are validated before any column is touched, so a rejected row never leaves partial data.
- **Storage:** typed columns (`INT64`, `FLOAT64`, `TIMESTAMP`, dictionary-encoded `STRING`) with validity bytes, sealed into fixed-size segments. Each segment keeps min/max per column, null counts and, for strings, the set of dictionary codes present (while there are 32 or fewer).
- **SQL subset:** `SELECT` with `COUNT(*)`, `COUNT`, `COUNT(DISTINCT)`, `SUM`, `AVG`, `MIN`, `MAX`; `WHERE` with `AND`/`OR`/`NOT`, comparisons, `BETWEEN`, `IN`, `IS [NOT] NULL`; `HOUR()`, `DATE()`, `WEEKDAY()`; `GROUP BY` up to 8 keys; `ORDER BY` alias, expression or ordinal; `LIMIT`; `EXPLAIN`; `--` comments. Errors point at the character that caused them.
- **Binder:** pushes `NOT` down to the leaves with De Morgan so three-valued logic stays correct in a filter that only keeps rows; folds string literals into dictionary codes (a value that is not in the dictionary turns the predicate into `FALSE` before any data is read); rewrites fractional literals on integer columns (`secs < 59.5` becomes `secs <= 59`); parses date literals for timestamp columns.
- **Zone maps:** every predicate is evaluated against each segment's statistics as *false* (skip it), *true* (every row matches, so skip the filter work) or *maybe*. `DATE()` is monotone and keeps pruning; `HOUR()` and `WEEKDAY()` do not.
- **Vectorised execution:** batches of 4,096 rows, branch-free selection-vector kernels with the scalar function chosen once per batch, column-at-a-time aggregate updates.
- **Aggregation strategies:** one accumulator for global aggregates, a dense array indexed by dictionary code / hour / weekday when the key domain is small, and a hash table on a composite key with a NULL mask otherwise. `SUM` overflow is detected and reported, never wrapped.
- **Parallelism:** morsel-driven: `std::jthread` workers pull segments from an atomic counter into thread-local group tables that are merged at the end. Results are identical for 1, 2, 4 and 8 threads (tested).
- **CLI:** `generate`, `query` (table, CSV or JSON output, `--explain`, `--stats`, `--naive`, `--no-zone-maps`) and `demo`.
- **Synthetic data:** a seeded generator for 13-column CDRs across 10 UK regions, four tariffs, voice/SMS/data/MMS, roaming in six countries, skewed cell popularity, heavy and light users, diurnal traffic, 1% late-arriving records, 0.2% duplicate re-sends, 0.5% unrated charges and optional corrupt lines.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/cdrq demo                                    # 500k CDRs in memory + 5 business queries
./build/release/cdrq generate --rows 1000000 --out cdr.csv --malformed 0.0005
./build/release/cdrq query --csv cdr.csv --stats --explain \
  "SELECT region, COUNT(*) AS calls, AVG(dropped) AS drop_rate FROM cdr
   WHERE event_type = 'voice' AND started_at >= '2026-11-23' AND HOUR(started_at) BETWEEN 17 AND 20
   GROUP BY region ORDER BY drop_rate DESC LIMIT 5"
```

## 📟 Example output

Real output from the commands above (1,000,000 generated rows with corrupt lines injected; the first rejects are listed and then left out here):

```text
-- loaded 999,476 rows into 16 segment(s) in 571 ms; 524 rejected
--   line 716: expected 13 fields, found 2
Scan  segments=16 rows=999476
  Filter:     (event_type IN {'voice'} AND started_at >= '2026-11-23 00:00:00' AND HOUR(started_at) BETWEEN 17 AND 20)
  Zone maps:  11 segment(s) skipped, 0 fully matching, 5 to read
  Execution:  dense array on region (11 slots), 5 thread(s)
  Sort:       drop_rate DESC
  Limit:      5
region           | calls | drop_rate
-----------------+-------+----------
Wales            |  1499 |    0.0240
Scotland         |  2884 |    0.0236
Northern Ireland |  1245 |    0.0153
South East       |  4605 |    0.0148
South West       |  2560 |    0.0113
(5 rows)
-- 278,580 rows scanned, 31,567 matched; segments: 11/16 skipped by zone maps, 0 fully matching; dense array on region (11 slots), 5 thread(s); 0.397375 ms
```

From `cdrq demo` (500,000 rows, revenue in pence):

```text
tariff   | events | revenue_p | subs
---------+--------+-----------+-----
PAYG     |  85715 |   1091554 | 3479
Contract | 190705 |    229787 | 7617
Business |  50425 |    215256 | 2004
SIM-only | 173155 |    206106 | 6900
(4 rows)
   segments skipped 0/31, rows matched 500,000, dense array on tariff (5 slots)
```

PAYG customers make up 17% of events but bring in 63% of usage revenue (£10,915.54 of £17,427.03); contract and SIM-only usage is mostly inside bundles. Errors are specific:

```text
$ cdrq query --csv cdr.csv "SELECT tariff, SUM(charge_pence) FROM cdr WHERE region > 'L'"
error: string column 'region' supports only =, !=, IN and IS NULL (strings are dictionary-encoded, not ordered) (at character 49)
```

### Benchmarks

`./build/release/cdrq_bench` on an Apple M-series laptop (8 hardware threads), 2,000,000 generated CDRs, release build, median of 5 runs (naive interpreter: one run):

```text
rows: 2000000, CSV 164 MiB, columnar 170 MiB, 31 segments, 8 hardware threads
generate: 1890 ms, load+encode: 1052 ms (1.90 M rows/s)
```

| Query | naive row-at-a-time | vectorised, 1 thread | vectorised, 8 threads | speed-up vs naive | rows matched | segments skipped |
|---|---:|---:|---:|---:|---:|---:|
| Revenue by tariff (dense agg, full scan) | 245 ms | 9.1 ms | 2.0 ms | 120x | 2000000 | 0/31 |
| Selective filter + group (1 region, voice) | 140 ms | 2.7 ms | 0.7 ms | 188x | 39916 | 0/31 |
| Last 3 days (zone-map pruning) | 171 ms | 1.2 ms | 0.5 ms | 350x | 199073 | 27/31 |
| High-cardinality hash agg (per subscriber) | 200 ms | 4.1 ms | 3.6 ms | 56x | 342476 | 0/31 |
| COUNT DISTINCT cells per day | 473 ms | 41.7 ms | 15.4 ms | 31x | 2000000 | 0/31 |

```text
zone maps (last-3-days query, 1 thread): 1.2 ms with, 2.3 ms without (1.8x)
batch size sweep (revenue by tariff, 1 thread): 64=10.1ms 1024=9.4ms 4096=9.4ms 16384=9.6ms 65536=9.7ms
```

What the numbers say: most of the win over the naive interpreter comes from typed columns and selection vectors (≈27× on one thread for a full scan); threads add another 4.5× on scans but little on the per-subscriber hash aggregation, where hashing and merging thousands of thread-local groups dominate. Batch size barely matters above ~1,000 rows on this machine. Columnar memory is *larger* than the CSV because every integer is stored as 64 bits without compression; see the limitations.

## 🏗 Project structure

```text
cdr-columnar-engine/
├── include/cdrq/          public headers
│   ├── value.hpp          types, Value, calendar maths, strict parsers
│   ├── table.hpp          Schema, Dictionary, ZoneMap, Segment, Table, TableBuilder
│   ├── csv.hpp            CsvReader, writer, type inference, loader with reject report
│   ├── generator.hpp      seeded CDR generator
│   ├── sql.hpp            tokens, AST, parser entry point
│   ├── plan.hpp           bound query, predicates, zone-map evaluation
│   ├── aggregate.hpp      GroupTable (single / dense / hash)
│   ├── executor.hpp       execute(), options, stats
│   ├── naive.hpp          reference interpreter
│   └── format.hpp         table / CSV / JSON output
├── src/                   implementation (one .cpp per concern)
├── apps/main.cpp          cdrq CLI
├── bench/bench_main.cpp   benchmark program (BUILD_BENCHMARKS=ON)
├── tests/                 GoogleTest suites, incl. differential fuzzing
├── docs/ARCHITECTURE.md
├── CMakeLists.txt, CMakePresets.json, .clang-format
```

## 🎯 Skills demonstrated

- **Data engineering internals:** columnar layout, dictionary encoding, zone maps and segment pruning, the same ideas used by Parquet, DuckDB and ClickHouse, implemented and measured rather than described.
- **Query processing:** a hand-written lexer and recursive-descent parser, a binder with semantic checks, De Morgan rewriting for correct SQL NULL semantics, constant folding and an `EXPLAIN` plan.
- **Performance engineering:** branch-free selection-vector kernels, strategy selection for aggregation, morsel-driven parallelism with thread-local state, and a benchmark that reports where the time goes, including where threads stop helping.
- **Correctness under pressure:** a differential test harness that fuzzes 200 queries against a reference interpreter with different thread counts, batch sizes and pruning on and off; overflow detection; reject reports instead of silent coercion.
- **Modern, safe C++20:** RAII and value semantics throughout, no raw `new`/`delete`, `std::jthread`, `std::bit_cast`, `std::variant`, `[[nodiscard]]`, strict warnings as errors, AddressSanitizer and UBSan in the test build, clang-format in CI on GCC and Clang.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev   # Debug + ASan/UBSan
cmake --preset release -DBUILD_BENCHMARKS=ON && cmake --build --preset release && ./build/release/cdrq_bench
```

55 tests: calendar maths, strict parsing, CSV edge cases, loader rejects, lexer and parser errors, binder rewrites, zone-map verdicts, filter kernels, aggregation semantics (NULL groups, empty inputs, overflow), thread-count independence, output formats, and the differential fuzzing suite.

## 📄 License

MIT. See [LICENSE](LICENSE). The mobile network and every record are invented; no real customer data is used.

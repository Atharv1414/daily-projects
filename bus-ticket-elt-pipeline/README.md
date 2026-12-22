# 🚌 Bus Ticket Sales ELT Pipeline

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![DuckDB](https://img.shields.io/badge/DuckDB-star%20schema-yellow)
![pandas](https://img.shields.io/badge/pandas-2.x-150458)

## Business problem

A regional bus operator receives one ticket-machine export per depot per day. The revenue team reports from those files, but the feeds are unreliable: files get re-sent under new names, transfers are cut off, a depot's software upgrade quietly changes the fare column from pence to pounds, and new stops appear on tickets days before the stop register lists them. Loading these naively double counts revenue or loads fares 100x too small. This pipeline loads the files incrementally into a DuckDB star schema behind a **data contract**, with control-total reconciliation, schema-drift detection, quarantine, row-level rejects and late-arriving dimension handling, so every input row is either loaded or explained.

## 🎯 Skills demonstrated

- **ELT design**: landing zone → validation gates → star schema, one transaction per file
- **Data contracts and schema-drift detection**: additive vs breaking changes, quarantine policy
- **Dimensional modelling**: fact + date/route/stop dimensions, Kimball inferred members for late-arriving stops
- **Idempotent incremental loading**: file manifest, SHA-256 duplicate detection, per-depot watermarks, ticket-level duplicate check, corrected files retried
- **Data quality and reconciliation**: control files (row count + fare total), row rules with reasons, "every row accounted for" test
- **SQL**: DuckDB DDL, `UPDATE … FROM … RETURNING`, `ON CONFLICT` upserts, window functions (`RANK`, share-of-total) in reporting views

## Features

- Seeded generator for 14 days × 3 depots (≈14,000 tickets) with planted problems: ~1% bad rows, a duplicate resend, an additive column (`device_id`), a breaking change (`fare_pence` → `fare_gbp`), a truncated file and two late-arriving stops
- Contract in code (`contract.py`): column names, logical types, 95%-threshold type inference
- Row rules (missing id, unparseable or wrong-day timestamp, depot mismatch, negative or non-integer fare, unknown ticket type or payment method, missing stop, in-file duplicate), plus two checks against the warehouse (unknown route, ticket already loaded from another file)
- Audit tables: `etl_file_manifest`, `etl_rejected_row` (raw JSON + reason), `etl_schema_change`, `etl_watermark`
- Reporting views: daily route revenue, payment mix, route revenue rank per depot, file health
- CLI: `bus-elt generate | run [--through DATE] | report`

## Architecture

```mermaid
flowchart LR
    T[Depot CSV + .ctl.json] --> M{Manifest<br/>name + SHA-256}
    M -- resend --> D[(duplicate)]
    M -- new --> C{Control totals}
    C -- mismatch --> Q[(quarantine)]
    C --> X{Contract<br/>drift check}
    X -- breaking --> Q
    X --> V[Row rules]
    V -- bad --> RJ[(rejected rows)]
    V -- clean --> W[Load txn]
    S[Stop register delta] --> DS[dim_stop]
    W -- inferred members --> DS
    W --> F[(fact_ticket_sale)]
    F --> VW[Reporting views]
```

More detail and design trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/bus-ticket-elt-pipeline && pip install -e .
bus-elt generate                      # writes data/landing and data/reference
bus-elt run --through 2026-12-07      # first week
bus-elt run                           # incremental: only new files
bus-elt report
```

## Example output

Real output from the commands above (seed 42). The first run loads days 1-7; the second run skips the 22 files already in the manifest and loads the rest:

```text
$ bus-elt run --through 2026-12-07
{
  "days_processed": 7,
  "files_loaded": 21,
  "files_quarantined": 0,
  "files_duplicate": 1,
  "files_skipped": 0,
  "late_files": [],
  "rows_loaded": 7899,
  "rows_rejected": 86,
  "inferred_stops_created": 2,
  "inferred_stops_completed": 2,
  "quarantine_reasons": {}
}

$ bus-elt run
{
  "days_processed": 14,
  "files_loaded": 15,
  "files_quarantined": 6,
  "files_duplicate": 0,
  "files_skipped": 22,
  "late_files": [],
  "rows_loaded": 5768,
  "rows_rejected": 51,
  "inferred_stops_created": 0,
  "inferred_stops_completed": 0,
  "quarantine_reasons": {
    "HAL_20261210.csv": "breaking schema change: removed fare_pence",
    "HAL_20261211.csv": "breaking schema change: removed fare_pence",
    "ABB_20261212.csv": "control mismatch: expected 258 rows, file has 221",
    "HAL_20261212.csv": "breaking schema change: removed fare_pence",
    "HAL_20261213.csv": "breaking schema change: removed fare_pence",
    "HAL_20261214.csv": "breaking schema change: removed fare_pence"
  }
}
```

```text
$ bus-elt report
== File health by depot ==
depot  files_loaded  files_quarantined  files_duplicate  rows_rejected  rows_quarantined
-----  ------------  -----------------  ---------------  -------------  ----------------
ABB    13            1                  0                46             221
HAL    9             5                  0                39             1794
KIR    14            0                  1                52             0

== Quarantined and duplicate files ==
file_name                status       reason
-----------------------  -----------  -------------------------------------------------
ABB_20261212.csv         quarantined  control mismatch: expected 258 rows, file has 221
HAL_20261210.csv         quarantined  breaking schema change: removed fare_pence
...
KIR_20261205_resend.csv  duplicate    same content as KIR_20261205.csv

== Rejected rows by reason ==
reason                     rows
-------------------------  ----
negative fare              32
unknown ticket_type        30
sold_at outside file date  27
unknown payment_method     26
missing ticket_id          22

== Schema changes ==
depot  change_type  column_name  is_breaking  files
-----  -----------  -----------  -----------  -----
HAL    added        fare_gbp     False        5
HAL    removed      fare_pence   True         5
KIR    added        device_id    False        8

== Late-arriving stops ==
stop_code  stop_name                   is_inferred  completed
---------  --------------------------  -----------  ---------
KIR901     Kirkstall Vale Retail Park  False        True
KIR902     Kirkstall Vale Hospital     False        True

== Revenue by depot ==
depot  tickets  revenue_gbp
-----  -------  -----------
ABB    5035     23832.7
HAL    3462     16472.5
KIR    5170     24418.5

== Payment mix ==
payment_method  tickets  share_pct
--------------  -------  ---------
contactless     7150     52.3
cash            2422     17.7
mobile          2288     16.7
smartcard       1807     13.2
```

## Key results

- **13,667 tickets loaded, 137 rows rejected with a reason, 0 rows unexplained**: for every loaded file, rows in = rows loaded + rows rejected (tested).
- **The pounds-for-pence change was caught on its first day**: depot HAL's 5 files from 10 December were quarantined instead of loading fares 100x too small.
- **A truncated file (221 of 258 rows) was stopped by its control file**, and the resent KIR file was logged as a duplicate, not double counted. Once a quarantined file or its control file is corrected, the next run loads it under the same name (tested).
- **2 new stops were used on tickets 3 days before the stop register listed them**; their tickets loaded on time against inferred members that were completed in place on day 6.
- **Two incremental runs give exactly the same totals as one full run**, and a rerun loads nothing (tested).

## Usage

| Command | What it does |
|---|---|
| `bus-elt generate [--out data] [--seed 42]` | Write the synthetic landing and reference zones |
| `bus-elt run [--data data] [--db warehouse.duckdb] [--through YYYY-MM-DD]` | Load new files up to a business day; prints a JSON run summary |
| `bus-elt report [--db warehouse.duckdb]` | File health, quarantines, rejects, schema changes, stops, revenue, payment mix |
| `python -m bus_ticket_elt ...` | Same CLI without the entry point |

## Project structure

```text
bus-ticket-elt-pipeline/
├── src/bus_ticket_elt/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py              # argparse CLI
│   ├── contract.py         # data contract + schema-drift detection
│   ├── data_generator.py   # seeded landing-zone generator with planted faults
│   ├── pipeline.py         # manifest, control totals, load transaction, watermarks
│   ├── report.py           # text report over the views
│   ├── validation.py       # row rules with reject reasons
│   └── sql/
│       ├── schema.sql      # star schema + ETL control tables
│       └── views.sql       # reporting views
├── tests/                  # 22 pytest tests, 98% coverage
├── docs/ARCHITECTURE.md
├── pyproject.toml
├── LICENSE
└── README.md
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

## License

MIT, see [LICENSE](LICENSE).

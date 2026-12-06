# 💊 Pharmacy CDC Replication Pipeline

A change data capture (CDC) pipeline that copies every change from **Fernleigh Pharmacy Group**'s dispensing system (fictional, 12 community pharmacies) into a DuckDB analytics warehouse, in order, exactly once, with full history. It starts from a snapshot taken while the shops keep trading, survives a transport that duplicates and reorders messages, a crash mid-batch, an online column addition and an incompatible type change, honours patients' erasure requests across every layer, and proves the result by reconciling all five tables against the source with checksums.

![Change events per round](docs/rounds.png)

## 🏛 Architecture

```mermaid
flowchart LR
    SRC[(Dispensing DB<br/>SQLite + CDC triggers)] -->|change log: LSN, txid, before/after| RD[Log reader]
    RD --> TX[At-least-once transport<br/>duplicates, reorders]
    TX --> BUF[Reorder buffer<br/>prev_lsn chain, whole transactions]
    SNAP[DBLog snapshotter<br/>low/high watermarks] -->|chunks| BUF
    BUF --> APP[Apply batch + checkpoint<br/>in one DuckDB transaction]
    APP --> BR[(bronze)] & SV[(silver)] & HI[(SCD2 history)]
    SV & HI --> GOLD[[gold marts]]
    SRC -. bucketed MD5 .- REC{{reconcile}} -.- SV
```

Design decisions, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** Python 3.11+, DuckDB (set-based merges, SCD2), SQLite (trigger-based change log), pandas, matplotlib, pytest + Hypothesis

## 🧩 The problem

The pharmacy chain wants its dispensing data in a warehouse for reporting (turnaround times, owings, stock), but the operational database cannot be locked or bulk-exported during trading hours, its change log is only kept for a short time, and the message transport between the two delivers some messages twice and out of order. Patients also have the right to have their personal data erased. The business question: **can the warehouse be kept identical to the live system, with full history, without ever pausing the shops, and can we prove it?**

## ✨ Features

- **Log-based CDC**: triggers write before/after images, the transaction id and a COMMIT marker into a change log inside the same source transaction, so rolled-back work never appears and committed work is never partial.
- **Incremental snapshot (DBLog algorithm)**: chunked key-range reads between low and high watermarks written into the log; rows the log changed inside the window are dropped from the chunk, so the snapshot never overwrites a newer value. No locks, no pause in streaming. The key range is fixed at the start so a busy table cannot keep it running forever.
- **Exactly-once effect over at-least-once delivery**: a reorder buffer follows each event's `prev_lsn` chain, drops duplicates and releases only whole transactions; every write is idempotent and the checkpoint commits with the data.
- **Crash recovery**: a new process resumes from the checkpoint (and the snapshot from its last finished chunk).
- **Medallion layers**: bronze (raw change log), silver (current state, soft deletes, "newer LSN wins"), SCD2 history with gap-free validity ranges, and gold marts.
- **Schema evolution**: added columns flow through at the exact point in the stream; incompatible changes (type change, dropped key) halt only that table, quarantine its events and are fixed with a resnapshot.
- **UK GDPR erasure**: a patient delete removes personal data from silver, every history version and the raw bronze images.
- **Data quality** without breaking replication: NHS number Modulus 11 check, quantity and owing bounds, prescription status flow, negative stock, recorded in `dq_issues`.
- **Reconciliation**: 64 bucketed MD5 checksums per table, drilling down only into differing buckets to name missing, extra and changed rows.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
pharmacy-cdc demo --charts docs     # the full scenario: snapshot, chaos, crash, schema changes, reconcile
pharmacy-cdc bench                  # snapshot and streaming throughput
pytest -q                           # 44 tests
```

Batch sizes can be tuned with `PHARMACY_CDC_POLL_SIZE`, `PHARMACY_CDC_CHUNK_SIZE` and `PHARMACY_CDC_APPLY_BATCH`.

## 📊 Key insights

Real output of `pharmacy-cdc demo` (20,000 transactions of history with the log purged, then 20,000 more streamed in 20 rounds):

```text
source: 20,000 transactions of history, change log purged (68,575 entries)
snapshot: 18,844 rows read while trading continued, 4 superseded by newer log events
schema: source added patient.exemption_code (online, nullable)
crash: process killed mid-batch; checkpoint stays at LSN 100,093
schema: upstream changed stock.on_hand from INTEGER to TEXT
halt: stock halted (stock: type change {'on_hand': ('INTEGER', 'TEXT')} needs a resnapshot); its changes go to quarantine
resnapshot: stock rebuilt from 216 rows in 0.02s

streamed 20,000 transactions: 63,643 change events applied in 338 batches (12.7s applying)
transport faults absorbed: 7,392 duplicate events dropped, 63 out-of-order runs re-sequenced
crash recovered from checkpoint: True; quarantined while halted: 4722

Reconciliation (bucketed MD5 checksums, live rows)
table         source  warehouse  buckets differing  result
------------  ------  ---------  -----------------  ------
pharmacy      12      12         0                  match
patient       2822    2822       0                  match
prescription  10879   10879      0                  match
rx_item       21772   21772      0                  match
stock         216     216        0                  match

Data-quality issues recorded (rows still replicated)
rule               events
-----------------  ------
positive_quantity  111
valid_nhs_number   62

erased patients with no personal data left in silver: 225
```

- **Nothing lost, nothing doubled.** After 7,392 duplicate deliveries, 63 out-of-order runs, a crash and a halted table, every table matches the source row for row.
- **The snapshot races real writes.** 4 rows changed inside a chunk's window and were correctly taken from the log instead. A Hypothesis property test throws random writes before, during and after every chunk read and checks the result always reconciles; it found that a busy table could keep a snapshot running forever, which the fixed key range now prevents.
- **Throughput** (`pharmacy-cdc bench`, Apple M2): snapshot **32,726 rows/s** (103,387 rows in 3.16 s); streaming **22,093 change events/s** (168,392 events in 7.62 s). With the chaotic transport's small batches the demo applies about 5,000 events/s, so batch overhead, not volume, is the cost to tune.
- **Business view from gold:** median turnaround from a prescription arriving to being dispensed is about 3 hours (p90 about 19 hours, overnight); bisoprolol 2.5mg has the highest owing rate at 1.4% of items.

![Items dispensed per day](docs/dispensing.png)

## 🏗 Project structure

```text
pharmacy-cdc-pipeline/
├── src/pharmacy_cdc_pipeline/
│   ├── model.py        events, table specs, errors
│   ├── source.py       SQLite source with CDC triggers, watermarks, chunk reads
│   ├── workload.py     seeded pharmacy transactions, NHS Modulus 11
│   ├── log.py          log reader, chaotic transport, reorder buffer
│   ├── pipeline.py     bootstrap, DBLog snapshot, streaming, schema handling
│   ├── warehouse.py    bronze / silver / SCD2 history, atomic apply, erasure
│   ├── quality.py      data-quality rules
│   ├── reconcile.py    bucketed checksum reconciliation
│   ├── marts.py        gold views
│   ├── scenario.py     end-to-end fault scenario
│   ├── report.py       charts
│   ├── config.py       settings from the environment
│   └── cli.py          pharmacy-cdc demo | bench
├── tests/              44 tests: unit, integration, property-based (Hypothesis)
└── docs/               ARCHITECTURE.md, charts
```

## 🎯 Skills demonstrated

- **CDC and streaming fundamentals**: LSNs, transaction boundaries, at-least-once delivery, idempotency, reordering, watermarks, checkpoints committed atomically with data.
- **Snapshot algorithms**: a working implementation of Netflix's DBLog incremental snapshot, tested with randomised concurrent writes.
- **Warehouse modelling**: bronze/silver/gold layers, SCD Type 2 with gap-free validity, soft deletes, set-based merges in DuckDB.
- **Operating a pipeline**: schema evolution and a schema registry, per-table halting with quarantine and resnapshot, crash recovery, reconciliation that names the bad rows.
- **Governance**: UK GDPR erasure through every layer including raw data, data-quality rules that report rather than corrupt replication.
- **Testing**: 44 tests, including Hypothesis properties for the reorder buffer and the snapshot, crash injection, and an end-to-end scenario test.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q
```

## 📄 License

MIT. See [LICENSE](LICENSE). Fernleigh Pharmacy Group is not real; every patient, NHS number and prescription is generated.

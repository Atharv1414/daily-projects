# Architecture: Pharmacy CDC Replication Pipeline

Log-based change data capture (CDC) from **Fernleigh Pharmacy Group**'s dispensing database (fictional; SQLite) into an analytics warehouse (DuckDB), built to survive what real CDC pipelines meet: a purged log, a snapshot taken while the shops keep trading, at-least-once delivery, crashes, schema changes and erasure requests.

```mermaid
flowchart LR
    subgraph Source["Source: dispensing DB (SQLite)"]
        T[(pharmacy · patient · prescription<br/>rx_item · stock)]
        TR[[triggers]]
        L[(_cdc_log<br/>LSN · txid · before/after · COMMIT · DDL · watermarks)]
        T --> TR --> L
    end
    subgraph Pipeline
        R[LogReader<br/>poll after LSN]
        X[ChaoticTransport<br/>duplicates · reorders]
        B[ReorderBuffer<br/>prev_lsn chain · whole txns]
        S[Snapshotter<br/>DBLog chunks + watermarks]
        P[Processor<br/>windows · schema · quarantine · DQ]
    end
    subgraph Warehouse["Warehouse (DuckDB)"]
        BR[(bronze_changes)]
        SV[(silver_*<br/>current state)]
        H[(hist_*<br/>SCD2)]
        C[(_checkpoint · _snapshot_progress<br/>_schema_versions · quarantine · dq_issues)]
        G[[gold marts]]
    end
    L --> R --> X --> B --> P
    S -- "low/high watermark" --> L
    S -- "SELECT chunk" --> T
    S -. chunk rows .-> P
    P -- "one transaction per batch" --> BR & SV & H & C
    SV & H --> G
    REC[reconcile<br/>bucketed MD5] --- T & SV
```

## Modules

| Module | Responsibility |
|---|---|
| `model.py` | `ChangeEvent`, `Op`, table specs (keys, PII columns), errors |
| `source.py` | SQLite schema, CDC triggers, transactions with COMMIT markers, online `ADD COLUMN`, watermarks, chunked key-range reads, log retention |
| `workload.py` | Seeded business transactions (prescriptions, dispensing, collection, deliveries, moves, erasures, failed transactions) with NHS Modulus 11 numbers |
| `log.py` | `LogReader`, `ChaoticTransport` (at-least-once, reordering), `ReorderBuffer` |
| `pipeline.py` | Bootstrap, DBLog incremental snapshot, streaming, schema handling, halting, resnapshot |
| `warehouse.py` | Bronze/silver/history tables, schema registry, atomic batch apply with the checkpoint, erasure |
| `quality.py` | Data-quality rules (NHS number, quantities, status flow, stock) |
| `reconcile.py` | Source-to-warehouse comparison with 64 bucket checksums |
| `marts.py` | Gold views: dispensing per day, turnaround, owings, status durations |
| `scenario.py`, `cli.py`, `report.py` | The end-to-end demo, benchmark and charts |

## Key decisions and trade-offs

| Decision | Chosen | Rejected, and why |
|---|---|---|
| Capturing changes | Triggers write row images into a log table in the same transaction, plus a COMMIT marker | Polling `updated_at` columns: misses deletes and intermediate states, and needs every table to carry a reliable timestamp. A real WAL reader (Debezium) is the production answer; the trigger log gives the same contract in a self-contained project. |
| Ordering and duplicates | Every event carries `prev_lsn`; the buffer releases only an unbroken chain, and only whole transactions | Trusting the transport's order: queues redeliver and reorder on retry. Relying on gap-free LSNs: logs can have gaps; the `prev_lsn` chain does not care. |
| Exactly-once effect | Idempotent writes (bronze `ON CONFLICT DO NOTHING`, silver "newer LSN wins", history keyed by LSN) **and** the checkpoint committed in the same DuckDB transaction as the data | Checkpointing separately (after the write): a crash between the two replays or skips a batch. Two-phase commit: needless with one warehouse. |
| Initial load | DBLog-style incremental snapshot: chunks between low and high watermarks in the log; rows touched inside the window are dropped from the chunk | A consistent full dump with locks: blocks the shops' tills. A dump then replaying the log: impossible once the log has been purged. |
| Snapshot end | The key range is fixed when a table's snapshot starts; later inserts arrive through the log | Reading until a chunk comes back short: the property test found that a busy table keeps the snapshot chasing new rows forever. |
| Schema changes | Added columns are applied (`ALTER TABLE`) at the exact point in the stream; type changes and dropped keys halt only that table, quarantine its events and need a resnapshot | Stopping the whole pipeline: one bad table would stall every report. Silently casting: corrupts data. |
| Bad data | Data-quality issues are recorded but the row is still replicated | Rejecting rows: the warehouse would no longer match the source, and reconciliation would fail for a reason that is upstream's to fix. |
| Erasure | A patient delete soft-deletes the silver row and nulls personal data in silver, every history version and the raw bronze images | Hard-deleting rows: breaks prescription history and foreign keys; leaving PII in history or raw zones is the usual GDPR failure in lakehouses. |
| Apply engine | Each batch is staged as a pandas frame and merged set-based in DuckDB | Row-by-row `INSERT`s: an order of magnitude slower in a column store. |
| Verification | Bucketed MD5 checksums of live rows, drilling into differing buckets only | Comparing counts: misses changed values. Comparing every row: does not scale to replicas over a network. |

## Performance (Apple M2, `pharmacy-cdc bench`)

| Stage | Volume | Time | Throughput |
|---|---|---|---|
| Incremental snapshot | 103,387 rows | 3.16 s | 32,726 rows/s |
| Streaming apply (no transport faults) | 168,392 change events, 192 batches | 7.62 s | 22,093 events/s |

In the demo the chaotic transport splits the stream into batches of at most 400 events, so it applies 63,643 events in 338 batches at about 5,000 events/s: per-batch overhead, not row volume, dominates small batches.

## Known limitations and next steps

- Single consumer. Partitioning by table (or by key hash) would allow parallel apply; ordering only matters within a key.
- In-flight snapshot chunks live in memory. After a crash the snapshot restarts from the last finished chunk, which is correct but repeats up to one chunk of reads.
- Dropped columns are kept in the warehouse and simply stop receiving values; there is no automatic archival.
- The resnapshot after a halt rebuilds current state; history for the halted period is kept in a renamed table rather than reconstructed.
- The trigger-based log adds write cost to the source; a production deployment would read the database's own WAL.

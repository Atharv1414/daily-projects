# Architecture

## Data flow

```mermaid
flowchart LR
    subgraph Landing zone
        T[Depot ticket CSVs<br/>+ .ctl.json]
        S[Stop register deltas]
        R[routes.csv]
    end
    T --> M{Manifest<br/>name + SHA-256}
    M -- new --> C{Control totals}
    M -- same content --> D[(duplicate)]
    C -- mismatch --> Q[(quarantined)]
    C -- ok --> X{Schema drift<br/>vs contract}
    X -- breaking --> Q
    X -- additive --> L[etl_schema_change]
    X -- ok --> V[Row validation]
    V -- bad rows --> RJ[(etl_rejected_row)]
    V -- clean --> W[Load transaction]
    S --> DS[dim_stop]
    R --> DR[dim_route]
    W --> DS
    W --> DD[dim_date]
    W --> F[(fact_ticket_sale)]
    F --> VW[Reporting views]
```

## Design decisions

| Decision | Why |
|---|---|
| Read every CSV as strings | Types are checked by the contract, not guessed by pandas, so a retyped column is detected instead of silently coerced. |
| Type inference uses a 95% threshold | A handful of bad values is a row problem for validation; only a systematic change is schema drift. |
| Additive drift is accepted, breaking drift quarantines the whole file | New columns cannot corrupt existing facts; a missing or retyped `fare_pence` would load wrong revenue. |
| Control file check before anything else | A truncated transfer looks like a valid CSV; only the sender's row count and fare total reveal it. |
| Manifest keyed by file name, duplicate detection by SHA-256 | Reruns skip silently; a resend under a new name is logged as a duplicate and never double counted. |
| Quarantined files are retried when the file or its control file changes | The sender can fix and resend under the same name. The new attempt replaces the old manifest row; unchanged files are still skipped. |
| Tickets already loaded from another file are rejected with that file's name | The fact load stays idempotent if a ticket arrives in two different files, and the repeat is explained rather than silently dropped. |
| Inferred stop members (Kimball late-arriving dimension) | Tickets are not held back because the stop register is behind; the member is completed in place, so surrogate keys on loaded facts stay valid. |
| One transaction per file | Rejects, dimension rows, facts, manifest row and watermark commit together or not at all. |
| No declared foreign keys on the fact | DuckDB cannot update a referenced row, which completing an inferred member needs. Integrity is enforced by inner joins in the loader and an orphan check in the tests. |

## Tables

| Table | Grain |
|---|---|
| `fact_ticket_sale` | one ticket sold |
| `dim_date`, `dim_route`, `dim_stop` | one day / route / stop |
| `etl_file_manifest` | one landing file |
| `etl_rejected_row` | one rejected source row, with its raw values and reason |
| `etl_schema_change` | one column difference in one file |
| `etl_watermark` | one depot |

## Limitations

- Breaking drift is quarantined, not mapped: the fix (for example a `fare_gbp * 100` mapping for depot HAL) is a deliberate contract change for a person to approve.
- Files are processed sequentially; at this volume (about 1,200 tickets a day) parallelism would add complexity for no gain.

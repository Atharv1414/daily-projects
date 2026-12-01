# Architecture

## Goal

Give a trips table on plain files the guarantees a warehouse table has: atomic
commits, consistent reads while writers are active, safe concurrent writers,
schema changes without rewrites, fast filtered reads, and deletes that really
delete. The design follows Apache Iceberg in a simpler form, small enough to
read in an afternoon.

## Storage layout

```
trips/
├── data/
│   └── started_date=2026-11-04/
│       └── 3f1c…e2.parquet           immutable, zstd-compressed, sorted by started_at
└── metadata/
    ├── v00001.metadata.json          one file per committed version, never edited
    ├── v00002.metadata.json
    └── snap-00002-9a1b2c3d.manifest.json   full file list (with stats) of snapshot 2
```

| Object | Contents | Mutable? |
|---|---|---|
| Data file | Parquet rows for one day partition | Never |
| Manifest | Every live data file of one snapshot: path, partition, row count, size, write schema id, min/max/null count per field id | Never |
| Metadata version | Schemas, partition spec, all retained snapshots, current snapshot id, snapshot log | Never; a new version is written instead |

The current table state is the highest `vNNNNN.metadata.json`.

## Commit protocol (optimistic concurrency)

```mermaid
sequenceDiagram
    participant W as Writer
    participant FS as Table directory
    W->>FS: read latest vN.metadata.json
    W->>FS: write new Parquet files (invisible: no snapshot references them)
    loop until published or conflict
        W->>FS: re-read latest vN
        W->>W: resolve(): what do I remove? still valid?
        W->>FS: write manifest + temp metadata file
        W->>FS: os.link(temp, vN+1.metadata.json)
        alt link succeeded
            FS-->>W: committed
        else vN+1 already exists (another writer won)
            W->>FS: delete my manifest, back off, retry
        end
    end
```

`os.link` fails if the target exists, so exactly one writer can create each
version, and readers never see a half-written document. A losing writer does
not just retry blindly; it re-runs the operation's **resolver** against the
new state:

| Operation | Removes | Conflicts when |
|---|---|---|
| `append` | nothing | never |
| `overwrite_partitions` | every file in the partitions it writes | the file set of those partitions changed since planning |
| `delete_where` (copy-on-write) | files containing matches | a file it rewrote is gone, or a new file could hold matching rows |
| compaction (`replace`) | the small files it merged | any of those files is gone |

On a conflict, the files the operation wrote are deleted, and the caller
re-plans. The demo shows a GDPR erasure being rejected because compaction
replaced files it was rewriting. Merging that blindly would have brought the
member's rows back.

## Reads

1. Choose a snapshot: the current one, a snapshot id, or `as_of_ms` (looked up in the snapshot log).
2. Choose a schema: the current schema for the current snapshot, or the snapshot's own schema for time travel.
3. **Partition pruning**: predicates on `started_at` are turned into day bounds. Strict bounds become inclusive, because truncating to a day loses precision.
4. **Stats pruning**: per-file min/max by field id. A missing stats entry means the column did not exist when the file was written, so all its values are null and no comparison can match.
5. Read the surviving files. Columns are mapped **by field id** to the read schema: renamed columns get their new name, and added columns are filled with nulls.
6. Apply the exact filter with Arrow compute. Pruning can be loose, but the result never is.

## Schema evolution

Each column has a permanent id. `add_column` (optional only) and
`rename_column` are metadata-only commits that add a new schema version. Data
files record the schema id they were written with, so a 2026-11-02 file
written with `duration_s` is read as `duration_seconds` today, and as
`duration_s` by a time-travel query to a snapshot from before the rename.

## Maintenance

- **Compaction** bin-packs files under 75% of the target size, per partition, into sorted target-size files. Data does not change, which the demo checks with a content hash. Appends that arrive while it runs are kept.
- **Snapshot expiry** drops old snapshots, then physically deletes data files and manifests that only expired snapshots referenced. After a GDPR delete, this step is what makes the erasure final: until it runs, time travel can still read the rows.
- **Orphan cleanup** removes unreferenced data files left by a writer that crashed after writing but before committing. Files younger than a safety age are skipped, so an in-flight write is never deleted.

## Design decisions and trade-offs

| Decision | Alternative | Why |
|---|---|---|
| Version file + `os.link` as the commit point | A catalog database row with compare-and-swap | No extra service; atomic on POSIX file systems. Object stores need a catalog or conditional PUT instead (see limitations). |
| One full manifest per snapshot | Iceberg's manifest list + reusable manifests | Simpler, and commit cost is negligible at this size; becomes O(files) per commit at large scale. |
| Copy-on-write deletes | Merge-on-read delete files | Reads stay simple and fast; GDPR deletes are rare, so rewrite cost is fine. |
| Day partitions on `started_at`, files sorted by `started_at` | Hour partitions | Days keep files large; sorting gives tight min/max ranges, so stats prune within a day. |
| Field ids, columns matched by id | Match by name | Renames are safe and need no rewrite; a dropped and re-added name can never resurrect old data. |
| Monotonic commit timestamps | Raw wall clock | The snapshot log stays ordered for time travel even if the clock steps back. |
| Arrow for I/O and filtering, DuckDB for SQL on top | DuckDB end to end | Keeps the format engine-neutral: any engine that can read Parquet can use the planned file list. |

## Limitations

- The commit relies on POSIX hard links. On S3/GCS/ADLS it needs a catalog (for example a database row with compare-and-swap) or conditional writes.
- Only `AND` filters with comparison operators; no `OR`, `IN` or `IS NULL` pushdown.
- Only day partitioning. There is no partition evolution and no hidden bucketing.
- Single-table transactions only.
- Metadata versions are never deleted. They are small JSON files, but a long-lived table would add a retention setting for them.

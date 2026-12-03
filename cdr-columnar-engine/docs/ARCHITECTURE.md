# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Ingest
        CSV[CSV bytes] --> Reader[CsvReader<br/>quotes, CRLF, embedded newlines]
        Reader --> Infer[infer_type<br/>99% rule on first 2,000 rows]
        Infer --> Validate[validate whole row<br/>or reject with line number]
        Validate --> Builder[TableBuilder<br/>append typed values]
        Builder --> Seal[seal segment<br/>min/max, nulls, code sets]
    end
    subgraph Query
        Text[SQL] --> Lex[tokenize] --> Parse[parse_sql: AST]
        Parse --> Bind[bind_query<br/>resolve, type-check, rewrite]
        Bind --> Prune[zone_check per segment<br/>False / Maybe / True]
        Prune --> Morsels[segment queue<br/>atomic counter]
        Morsels --> W1[worker 1<br/>filter_batch + GroupTable]
        Morsels --> W2[worker n<br/>filter_batch + GroupTable]
        W1 --> Merge[merge group tables]
        W2 --> Merge
        Merge --> Out[map to SELECT order,<br/>sort NULLS LAST, limit]
    end
    Seal --> Prune
```

| Layer | Files | Responsibility |
|---|---|---|
| Values | `value.hpp/.cpp` | Column types, `Value` variant, calendar maths, strict number and timestamp parsers |
| Storage | `table.hpp/.cpp` | Schema, string dictionary, column chunks with validity bytes, zone maps, segment sealing |
| Ingest | `csv.hpp/.cpp`, `generator.hpp/.cpp` | CSV reading and writing, type inference, reject report, synthetic CDRs |
| Language | `sql.hpp`, `lexer.cpp`, `parser.cpp` | Tokens, AST, recursive-descent parser with positioned errors |
| Planning | `plan.hpp`, `binder.cpp`, `pruning.cpp` | Name resolution, typing, NOT push-down, constant folding, zone-map evaluation, EXPLAIN text |
| Execution | `executor.hpp/.cpp`, `filter.cpp`, `aggregate.hpp/.cpp` | Selection-vector kernels, aggregation strategies, morsel parallelism, sorting |
| Oracle | `naive.hpp/.cpp` | Row-at-a-time three-valued-logic interpreter used by tests and benchmarks |
| Interface | `format.hpp/.cpp`, `apps/main.cpp` | Output formats and the CLI |

## Key design decisions

### 1. Segments of 65,536 rows with zone maps

*Chosen:* rows are appended into fixed-size segments; when one fills it is sealed and min/max, null count and (for strings) the small set of dictionary codes present are computed once.
*Why:* CDR exports are almost time-ordered, so `started_at` ranges per segment are narrow and a "last N days" query skips most of the data (27 of 31 segments in the benchmark). Segments are also the natural unit of parallel work.
*Rejected:* per-column B-trees or bitmap indexes. They speed up point lookups that this workload does not have, cost far more memory and must be maintained on every append. Smaller segments prune more precisely but add per-segment overhead; 65,536 rows keeps overhead negligible while the test suite uses tiny segments to exercise boundaries.

### 2. Three-way zone-map verdicts (False / Maybe / True)

Most engines only use statistics to skip data. Returning *True* as well lets the executor skip the filter entirely for segments where every row must match (e.g. `id > 4` on a segment whose minimum id is 5). The subtle part is NULLs: a comparison is never true for a NULL row, so a segment that contains NULLs can never be proven to match a comparison. `with_nulls()` downgrades True to Maybe in that case, and unit tests pin it down.

### 3. NOT is removed in the binder, not evaluated at run time

A filter only keeps rows whose predicate is TRUE. Evaluating `NOT p` as "rows not selected by p" would wrongly keep rows where `p` is UNKNOWN (NULL). Instead the binder pushes negation to the leaves with De Morgan's laws and negated operators (`NOT (a = 1)` becomes `a != 1`, `NOT (x BETWEEN ...)` becomes `NOT BETWEEN`, `NOT IN`, `IS NOT NULL`). Every leaf already rejects NULL inputs, so the result is exactly SQL's three-valued logic without carrying an UNKNOWN state through the kernels. The reference interpreter does evaluate UNKNOWN explicitly, and the differential tests compare the two.

### 4. Dictionary encoding without order

*Chosen:* one dictionary per string column for the whole table, codes assigned in first-seen order.
*Trade-off:* codes are not sorted, so `<` / `>` and `MIN`/`MAX` on strings are rejected with a clear message rather than giving wrong answers. In exchange, appends never re-encode existing data and equality, `IN` and grouping work on 32-bit integers. A literal that is not in the dictionary is folded to `FALSE` at bind time, so `region = 'Atlantis'` reads nothing.
*Rejected:* sorted dictionaries (need a rebuild or a second mapping on every new value) and per-segment dictionaries (faster to build, but grouping across segments would need a code translation step).

### 5. Selection vectors, batches and branch-free kernels

Each batch of 4,096 rows starts with a selection vector of row indexes. A leaf narrows it in place: `sel[out] = row; out += keep(row);` - an unconditional write and an add instead of a branch, which matters when selectivity is near 50%. AND applies children in sequence (later predicates see fewer rows); OR evaluates each child on a copy and merges sorted selections. Scalar functions (`HOUR`, `DATE`, `WEEKDAY`) are dispatched once per batch by instantiating the kernel with a specialised getter lambda. The batch-size sweep shows the size barely matters above ~1,000 rows on Apple silicon, which has large caches; 4,096 is a conservative default.

### 6. Three aggregation strategies

| Strategy | When | Cost per row |
|---|---|---|
| Single group | no `GROUP BY` | none for keying |
| Dense array | one key whose domain is small: dictionary codes, `HOUR` (24), `WEEKDAY` (7) | an array index (`slot = key + 1`, slot 0 is NULL) |
| Hash table | anything else (up to 8 keys) | build a 72-byte key, hash, probe |

The dense path turns grouping into array indexing and is the common case for this workload (region, tariff, event type, country, hour). Aggregates are updated column-at-a-time: one aggregate over the whole batch before the next, so the type switch happens per batch.

### 7. Morsel-driven parallelism with thread-local state

Workers (`std::jthread`) take whole segments from an atomic counter and aggregate into their own `GroupTable`; tables are merged once at the end. There are no locks on the hot path, and load balances itself because a thread that draws cheap segments simply takes more. The cost appears for high-cardinality grouping: every thread builds its own copy of thousands of groups and the merge is single-threaded, which is why the per-subscriber query only gains 1.1x from 8 threads. A partitioned (radix) hash aggregation would fix that; see next steps.

### 8. A reference interpreter as test oracle

Writing a second, deliberately naive engine (boxed `Value`s, AST walked per row, explicit UNKNOWN, `std::map` grouping) costs ~400 lines and buys a strong correctness check: the fuzzer generates nested AND/OR/NOT predicates over every column type, NULL-heavy columns, fractional literals on integer columns, time functions and all aggregate kinds, and requires identical results with 1 or 3 threads, odd batch sizes and pruning on or off. It also gives the benchmark an honest baseline.

### 9. Loader validates first, appends second

A row is checked against every column type before anything is appended, so a corrupt line can never leave columns with different lengths. Rejects are counted with line numbers; past a configurable ratio (default 5%) the load fails loudly instead of quietly dropping a large part of the file. Type inference accepts a type when 99% of sampled non-empty values parse as it, so a single corrupt timestamp in the sample does not turn `started_at` into a string column.

## Correctness details worth knowing

- `COUNT(*)` with no `GROUP BY` returns one row even when nothing matches; with `GROUP BY` and no matches it returns no rows (standard SQL).
- Aggregates ignore NULL inputs; `SUM`/`AVG`/`MIN`/`MAX` of no values is NULL; NULL keys form their own group.
- `ORDER BY` puts NULLs last in both directions.
- `SUM` on integers uses checked addition (`__builtin_add_overflow`) in both accumulation and the parallel merge and raises an error instead of wrapping.
- `-0.0` and `0.0` group together (floats are keyed by their bit pattern after folding negative zero).
- Calendar maths uses floor division, so timestamps before 1970 give correct hours, dates and weekdays.

## Known limitations

- **No compression.** Integers are stored as 64-bit values and validity as one byte per row, so the in-memory table (170 MiB) is larger than the CSV (164 MiB). Frame-of-reference / bit-packing for integers, delta encoding for timestamps and bitmaps for validity would cut this by roughly 5x.
- **Single table, no joins**, no arithmetic expressions in the SELECT list, no `HAVING`, no subqueries.
- **In-memory only:** there is no on-disk columnar format; every run re-parses CSV (about 1.9 M rows/s).
- **Single-threaded load** and single-threaded merge of group tables.
- Float `SUM` results can differ in the last bits between thread counts because addition order changes; tests compare floats with a relative tolerance.

## Next steps

1. Lightweight compression (bit-packing, RLE for sorted columns) with kernels that filter on compressed data.
2. A persisted segment file format (header, column offsets, zone maps) so data is loaded once and memory-mapped.
3. Radix-partitioned parallel hash aggregation for high-cardinality keys.
4. SIMD comparison kernels (the branch-free loops already auto-vectorise partly; explicit `std::experimental::simd` or intrinsics behind a portable fallback).
5. `HAVING`, arithmetic expressions and a hash join against a small dimension table (cells to sites).

# Architecture

## One batch

```mermaid
sequenceDiagram
    participant L as Log (SQLite)
    participant T as Tables (memory)
    participant C as Operators (memory)
    participant V as Views (SQLite)
    L->>T: up to 1,000 events after the last position
    T->>C: rows out (−1) and rows in (+1), added up
    C->>V: BEGIN
    C->>V: lines out and lines in, for every view
    C->>V: refused events, new position
    C->>V: state of the operators (every 50th batch)
    C->>V: COMMIT
```

## The idea

A Z-set is a set of rows with whole-number weights. A table has weights above zero. A change has +1 for rows that appear and −1 for rows that go; an update is one of each. Applying a change is addition, so changes can be combined, split and reordered, and the end is the same. A property test checks that batch size does not matter.

For a view *Q* and a change *Δ* the engine needs `Q(T + Δ) − Q(T)` without reading `T`.

| Operator | Change of the output | What it remembers |
|---|---|---|
| filter, select, union all | the operator applied to the change | nothing |
| join | `ΔA ⋈ B + (A + ΔA) ⋈ ΔB` | both sides, by key |
| left join | the same, and the line with NULLs goes when a key gets its first match and returns when it loses its last | both sides, by key |
| group by | old line out, new line in, only if they differ | one total per group and measure |
| min, max | as group by | every distinct value with its count |
| distinct | a row when its weight passes zero | every distinct row with its weight |
| top N | old top out, new top in | every row, sorted |

`min`, `max`, `distinct` and `top N` have to remember everything. If the largest value is withdrawn, the next one must come from somewhere.

## Decisions

### A definition with two meanings

A plan can be turned into operators and into SQL. The two paths share only the definition: DuckDB plans, joins and adds in its own way. So agreement between them is evidence, and any difference is a bug in one of them.

NULL was the main source of care. NULL matches nothing in a join, is left out of sums, sorts last, forms one group in `GROUP BY`, and `NULL OR TRUE` is true. Dividing was the main surprise: `-1 // 2` is −1 in Python and 0 in SQL. That matters when a price is corrected to less than what was already refunded.

### Money is whole pence and rates are basis points

Taking a float away does not undo adding it: `0.1 + 0.2 - 0.2` is not `0.1`. Totals that live for years and take removals would drift. The engine has no floats at all.

### Ties are settled

With two rows of equal value, "top 3" has several right answers. The engine and DuckDB would each pick one, and so would the same engine after a restart. So every top-N is ordered by the whole row in the end.

### Views and position in one transaction

If they were stored separately, a crash between the two would repeat a batch or lose it. Because the views, the refused events and the position in the log are in one database, one transaction covers them.

The operators' state is large, so it is stored only every 50th batch. After a crash the engine:

1. loads the last state, made at position *s*;
2. reads the log from *s* to the position *p* of the views;
3. pushes that through the operators and **throws the output away**, because the views already have it;
4. goes on from *p*.

This works because the same events always give the same changes: the engine uses no clock and no random numbers. A test crashes about every third batch, restarts from the file each time, and compares the result with a run that never crashed.

If a batch fails, memory is ahead of the database. The engine then refuses to go on, and a new one recovers from the file.

### Versions instead of arrival order

Each event carries the version of its row. An older version than the known one changes nothing, and a deleted row leaves its version behind so that a late update cannot bring it back. Refunds may arrive before their order. The join simply has no match yet, and there is no time limit after which a late event is dropped, which windowed stream joins need.

* **Cost:** deleted rows leave a small entry for ever.

### Changed definitions

The SQL of all views is hashed. If the hash differs from the stored one, the views are emptied and filled again from the log, in one transaction. There is no attempt to keep the views that did not change: simpler, and a full load of 322,000 events takes about four seconds before writing.

### Rejected alternatives

* **Materialized views in a database.** PostgreSQL recalculates the whole view on refresh. Incremental support elsewhere tends to exclude the difficult operators.
* **Flink or Materialize.** The right choice in production. The point here was to understand and show what they do.
* **Triggers that adjust totals.** Every combination of view and correction needs its own code, and each one can be wrong.
* **Pickle for snapshots.** Loading a pickle can run code. The state is plain lists, stored as compressed JSON.

## Limits and next steps

* All state is in memory, in one process. The next step is state on disk by key, and splitting the work by key between processes.
* Python makes a row cost microseconds. The design would carry over to a compiled language or to operators that work on columns.
* A single event can cause a large change (a seller's commission). The time is then that of the large change; nothing is spread out.
* The log is never shortened. With a snapshot, events before it could be archived, but a changed definition would need another way to fill its views, such as from the current tables.
* The top-N list is a sorted Python list, so a partition with millions of rows would need a tree.
* `GROUP BY` needs a key. A total over everything would return one line for an empty table, which is a special case that no view here needs.

# Architecture

## From scanner to recall

```mermaid
flowchart TD
    D[Factory devices] -->|submit_event| K{Seen this<br/>reference before?}
    K -->|same content| DUP[Counted, ignored]
    K -->|different content| Q[(Quarantine)]
    K -->|new| I[(event_inbox<br/>monthly partitions)]
    I -->|process_inbox<br/>SKIP LOCKED| A{apply_event}
    A -->|needs a lot, stock or event<br/>not heard of yet| W[Waiting]
    W -->|woken when it arrives| I
    W -->|too long| Q
    A -->|makes no sense| Q
    A -->|fine| E[(applied_event)]
    E --> M[(stock_move<br/>append-only ledger)]
    E --> G[(lot_edge<br/>what is in what)]
    G --> C[(lot_closure<br/>every ancestor, with route count)]
    C --> R[Recalls, allergen check,<br/>recall-size report]
    M --> R
```

All logic is in SQL and PL/pgSQL. The migrations are ordered and each holds one layer: reference data, inbox, lots and stock, genealogy, recalls, event handlers, worker, reports, access.

## Decisions

### The inbox keeps everything, and errors have two kinds

A message is stored before it is understood. When applying it fails, the question is whether time could fix it. "I have never heard of that lot" usually means another scanner is out of range, so the event **waits**, filed under the name of what it needs, and is woken when that arrives. "Minus five grams" will never be right, so it is **quarantined**. Each event runs in its own subtransaction, and only this project's error codes are treated as bad data. A deadlock or a bug stops the worker instead of being filed as somebody's mistake.

*Rejected:* sorting by event time before processing (you never know whether you have everything), and retrying everything on a timer (wasteful, and the delay adds up along a chain).

### A count is a statement about a moment

Stock is counted at 15:00. At 17:00 a scanner reconnects and reports that 9 kg were used at 14:00. The first version subtracted them, so they left twice: once in the count's adjustment and once now. Stock went to zero and everything downstream stalled.

Now every movement is compared with the latest count of that lot. If it happened before the count, the same transaction books an opposite adjustment. The ledger shows where the goods went, and the shelf quantity stays as counted. Late counts are compared with the books as at the time of the count. The generator keeps its own record of physical stock, and a test requires every lot to match it to the gram.

### Corrections add rows, they never edit

`void` books the opposite of an event and is refused once something else depends on it. `correct_input` ("it was lot B, not lot A") is allowed even after the batch has been used, because that is when getting it right matters most. Old edges are closed, not deleted, so the original claim can still be read. Voiding a batch that was corrected returns stock to the corrected lot.

### Closure table with route counts

`lot_closure` holds every ancestor and descendant pair. Removing a link from a plain closure is hard: is there another way from A to D? Each pair therefore stores the **number of distinct routes**. Adding a link between P and C adds `routes(A→P) × routes(C→D)` to every pair around it, and removing it subtracts the same. A pair is deleted when its count reaches zero. Tests compare the table with a full recount after every kind of change.

Is it worth it? On a year of data:

| Question | Recursive query | Closure table |
|---|---:|---:|
| Everything made from one lot | 0.19 ms | 0.06 ms |
| Everything in one meal | 0.06 ms | 0.06 ms |
| Reach of every raw lot | 15.1 ms | 6.5 ms |

For single traces it makes no practical difference: the recursive query is already fast, because chains are short. The closure earns its place by making the allergen check, the recall scope and the recall-size report plain joins. If those did not exist I would drop it. It costs 6.4 MB against 3.2 MB for the edges.

### A recall may grow by itself but never shrink

Opening a recall holds every descendant. Later events are checked against open recalls, so a batch reported an hour late is held the moment it is known. If a correction shows a lot was never affected, it is marked for review and stays on hold until a named person releases it with a reason. A held lot that leaves anyway is recorded, with an alert: events describe what happened, and refusing them would only hide it.

### Locking, learned by measuring

The worker uses `FOR UPDATE SKIP LOCKED`, which looks parallel. With two workers it was first more than 20 times **slower** than with one. There were four separate causes:

1. **Corrections** need the family tree exclusively, and workers already sharing it deadlocked when both wanted more. Corrections now run in a transaction of their own.
2. **Batches** keep every lot lock until commit, and neighbouring events share lots. The default is now one event per transaction.
3. **`FOR UPDATE` conflicts with foreign-key checks.** Inserting genealogy rows takes a key-share lock on every ancestor lot, in no useful order. Stock updates never change a key, so `FOR NO KEY UPDATE` is enough, and this alone made two workers six times faster.
4. **Waking** a waiting message could block on the worker already handling it. Those are now skipped, and a rescue pass at the end finds any that fell in the gap.

| Workers | Seconds for 3,188 messages | Messages/s |
|---:|---:|---:|
| 1 | 2.11 | 1,514 |
| 2 | 1.38 | 2,306 |
| 4 | 1.04 | 3,077 |
| 8 | 1.61 | 1,978 |

Past four workers they mostly wait for each other. The invented factory sends about 55 messages a day, so one worker is plenty and a second is for availability.

### Smaller choices

- **Whole grams in `bigint`.** No rounding in the ledger. Edge weights are rounded when one batch has several outputs, by at most a gram each.
- **Uniqueness outside the partitioned inbox.** A unique constraint there would have to include the month, and a resend just after midnight on the first would get through.
- **Trace shares assume well-mixed batches.** They are for judging exposure. Recall scope does not use them: any contact counts.
- **Roles.** Devices can only call `submit_event`. Quality staff open and release through functions. Nobody but the owner writes to tables.

## Known limitations

- One site. Transfers between sites would need an event type of their own.
- Packaging is not traced, although real recalls can start there.
- `correct_input` moves a batch's whole use of a lot, not part of it.
- A count older than the newest one for the same lot changes nothing, even if the newest was wrong.
- The genealogy lock is one lock for the whole factory. That is fine at this size; several factories in one database would need one each.
- Old inbox partitions can be detached, but nothing does it on a schedule.

## Next steps

Notify quality staff when an alert is raised (`LISTEN`/`NOTIFY`), add transfers between sites, and export recall data in the GS1 EPCIS format that retailers use.

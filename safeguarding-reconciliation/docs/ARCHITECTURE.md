# Architecture

## The shape of a day

```mermaid
sequenceDiagram
    participant Job as Nightly job
    participant API
    participant DB as SQLite
    participant E as MatchEngine
    participant P as Analysts
    Job->>API: cashbook, ledger, two statements
    API->>DB: store each file whole, or refuse it
    Job->>API: POST /runs/{day}
    API->>DB: fingerprint of files + decisions + settings
    alt nothing new
        DB-->>Job: the run that already exists
    else
        DB->>E: items still open up to this day
        E-->>API: groups, open items, refusals
        API->>API: Position by two routes. Equal?
        API->>DB: new version of the day, matches, breaks
    end
    P->>API: propose a match, a second person approves
    Job->>API: POST /runs/{day} again, giving version 2
```

`Domain` knows nothing about files or databases. `Application` owns both. `Api` and `Cli` are thin. The simulator lives beside the CLI because production code should not be able to reach it.

## The two figures

* **Owed** is the sum of customer balances above zero.
* **Money that can be counted on** is the cashbook balance, less receipts the bank has not booked, less bank debits nobody can explain.

The same figure can be reached from the other side: the bank balance, less payments still to leave, less credits nobody can explain. The two are equal exactly when every match adds up and no item has been lost. That is why `Position` calculates both and why every accepted match must balance to the penny.

This view is cautious on purpose. A customer is credited the moment their card is charged, but the money arrives a day later, so the firm has to cover the gap itself. In the rehearsal it does so by aiming £5,000 above what it owes. That number is a setting of the simulation, not a rule.

## Matching

| Rule | Evidence | Why it is safe |
|---|---|---|
| Reference | same reference, same amount | references are practically unique |
| BatchReference | bulk-file name, and the whole file's total | the bank would have to be wrong twice |
| TruncatedReference | first 18 characters, same amount | only if unique in both directions |
| ReferenceTotal | everything open under one reference nets to zero | corrections, reversals, credits taken back |
| AmountAndDate | blank reference, same amount and scheme, close dates | only if unique in both directions |
| CutOffWindow | card receipts next to each other in time | unique, and unlikely to be luck |
| CutOffWindowLessOne | the same with one receipt held back | unique, and unlikely to be luck |
| SubsetSum | any combination of receipts | almost always refused beyond a dozen receipts |

### How likely is luck?

If a search tries `C` combinations and their totals could land on `T` different values, about `C / T` wrong ones land on the target. `T` is taken as the sum of all the receipts divided by their greatest common divisor, because ten receipts that are all multiples of £5 have far fewer places to land.

It is an estimate. Totals bunch around the middle, so the true figure is higher there and lower at the edges, and people prefer round numbers. It is good enough to separate "about 0.01" from "about 8,000", which is the decision being made. The remaining errors, 1.3% of settlement matches, fit a limit that allows up to one expected coincidence in twenty.

The full combination search is the least useful rule, and it is worth saying so. With 30 receipts it finds an answer in 4 ms and that answer is nearly always meaningless. It stays because it settles quiet days with few receipts, and because the refusal ("several sets add up") tells the analyst what to ask for.

## Decisions and what was turned down

**Refuse, rather than score and pick the best.** A score invites a threshold, and a threshold invites somebody to lower it on a busy day. A wrong match is also worse than none: it closes two items that should be open, and the proof cannot see it, because the amounts agree.

**Versions, rather than updates.** Everything is append-only, guarded by triggers. A day can be run again until the next day has been run, and then it closes. Reopening history would mean recalculating every later day, so late items are booked on the next open day, as an accountant would do.

**Bank lines from the statement, not from a payment API.** An end-of-day statement has an opening and closing balance, so a missing one is noticed at once. Webhooks do not have that property.

**Pence as `long`.** `decimal` would work, but whole numbers make the subset search simple and rule out half-pennies.

**SQLite with plain SQL.** One writer, a few hundred to a few thousand lines a day, and rules that belong in the database (`CHECK`, triggers, partial unique indexes). An ORM would have hidden the parts worth reading. For several writers at once this would move to PostgreSQL.

**Same day's matches are ignored on a re-run.** Without this, version 2 of a day would find version 1's items already taken and report no matches at all.

## Failure handling

| What happens | Result |
|---|---|
| A file is sent twice | 200 with `alreadyHeld`, nothing added |
| Different content under a used name or entry id | 409, nothing added |
| A statement is missing | 409 when the next one does not follow on, and the day cannot be run |
| A CSV has bad lines | 422 listing up to 20 of them, nothing added |
| The proof fails | 500, the run is not saved. This would be a bug |
| A person approves their own match | 409 from the service, and a trigger behind it |

## Limitations

* The rules are a simplified model. A real firm also has to deal with things such as acknowledgement letters, several currencies, insurance or guarantees in place of cash, and regulatory returns.
* The accuracy figures come from a simulated bank whose faults I chose. A real acquirer's cut-offs may be messier.
* Bank statements are GBP only, one statement per account per day.
* API keys suit a demo. A real deployment would use the firm's single sign-on.

## Next steps

* Solve one day's settlements together. The batches cover the day without gaps, so one certain batch would pin down its neighbour.
* Read the acquirer's own settlement report where there is one, which removes the need to infer anything.
* An alert when a break passes a chosen age or size.

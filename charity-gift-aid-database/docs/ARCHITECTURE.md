# Architecture: Charity Donations & Gift Aid Database

## Data model

```mermaid
erDiagram
    charity ||--o{ supporter : has
    charity ||--o{ campaign : runs
    charity ||--o{ fund : holds
    supporter ||--o{ gift_aid_declaration : makes
    supporter ||--o{ donation : gives
    supporter ||--o{ mandate : signs
    mandate ||--o{ collection_job : "one per due date"
    collection_job |o--o| donation : "paid creates"
    fundraising_team ||--o{ fundraising_team : parent
    fundraising_team ||--o{ fundraising_page : has
    fundraising_page ||--o{ donation : raises
    gift_aid_claim ||--o{ gift_aid_claim_line : lists
    gift_aid_claim ||--o{ donation : claims
    gift_aid_claim ||--o{ gift_aid_adjustment : nets
    donation ||--|| donation_intake : "idempotency key"
```

Every tenant-owned table carries `charity_id`. Foreign keys between tenant tables are **composite**, for example `(charity_id, supporter_id)`, so the database itself rejects a donation from one charity's supporter recorded against another charity. Row-level security is not the only safeguard.

## A gift's journey

```mermaid
sequenceDiagram
    participant W as Webhook / worker
    participant DB as record_donation()
    participant C as classify_gift_aid()
    participant B as build_gift_aid_claim()
    W->>DB: key, supporter, amount, date
    DB->>DB: INSERT donation_intake ON CONFLICT DO NOTHING
    alt key already used
        DB-->>W: original donation_id (or 23505 if amount differs)
    else new
        DB->>DB: INSERT donation (routed to its month's partition)
        DB-->>W: new donation_id
    end
    B->>B: pg_advisory_xact_lock(charity)
    B->>C: classify pending gifts up to period end
    C-->>B: eligible / ineligible (reason) / gasds
    B->>B: individual lines + recursive £1,000 packing + GASDS running cap
    B->>B: mark donations claimed, apply refund adjustments, total the claim
```

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Money type | `bigint` pence | `numeric(12,2)`, `money` | Exact, fast and unambiguous. `money` depends on locale. Reclaim is `amount / 4`, rounded down to the penny, so a claim is never overstated. |
| Idempotency on a partitioned table | A separate `donation_intake(charity_id, key)` table | A unique constraint on `donation` | A unique constraint on a partitioned table must include `received_on`, so the same key could be reused on another date. The extra table costs one insert per gift. |
| Partitioning | Monthly range on `received_on` | None, or yearly | Claim periods, financial-year reports and dashboards all filter on date, so pruning helps (one partition scanned in the April test). **Cost:** lookups by supporter without a date have to plan and probe all 84 partitions. The bench shows about 29 ms, mostly planning, with or without the index. Yearly partitions or a `supporter_giving_summary` table would fix it; I left this unfixed so the trade-off is visible. |
| Declaration overlap | An `EXCLUDE` constraint on `daterange` | A trigger check | Declarative and safe under concurrency, where a trigger check has race windows. Cancelling trims the range so history is kept. |
| Claim concurrency | `pg_advisory_xact_lock(hash(charity))` | `SERIALIZABLE`, or `LOCK TABLE` | Builds for one charity run one at a time while gift intake carries on. The second builder waits, then finds nothing left and returns null. |
| Aggregation packing | A greedy recursive CTE | A running-sum bucket (`ceil(cumsum / 1000)`) | The bucket approach can exceed £1,000 by up to one gift and break HMRC's rule. Greedy packing never does, and the cost (one recursion step per small gift) is fine at tens of thousands. |
| Queue | `FOR UPDATE SKIP LOCKED` plus a partial index on queued jobs | An external broker | The jobs and the donations they create commit in the same transaction, so a lost message can't create or drop a gift. The partial index keeps the hot query fast however much history builds up (0.27 ms against 7.3 ms). |
| Worker leases | `locked_by` and `locked_at`, completion checked against the owner, timed requeue | Advisory locks held while working | A crashed worker's lease expires on its own, and a slow worker that lost its job gets 55000 instead of overwriting the new owner. |
| Tenancy | One schema, `charity_id` and forced RLS | Schema per tenant | One set of migrations, and reports can be run across tenants by the platform owner. FORCE means even the owner role is filtered. |
| Worker scope | A separate permissive policy for `giving_worker` | Setting `app.charity_id` for each job | The worker is a single trusted process serving every charity, and its grants are limited to the queue, mandates, gifts and one column of `supporter`. |
| Materialised view security | A security-barrier view filtering by `current_charity()` | Granting the materialised view directly | Materialised views can't have RLS policies, so the raw view isn't granted to anyone except the owner. |
| Audit | One `audit_log` storing only changed columns as JSONB | History tables per entity | Small, generic, and point-in-time state can still be rebuilt with `supporter_as_of()`. Inserts of gifts aren't audited because the row is its own record, which saves most of the write volume. |
| Erasure | Clear personal fields and keep the row | Delete the supporter | Gift records have to be kept for six years for HMRC. Claim lines keep the copy HMRC needs, and the function says so. |

## Testing approach

`scripts/test.sh` runs `initdb` to create a throwaway cluster, applies every migration, loads a small seed (about 4,500 supporters), then runs each `tests/test_*.sql` inside `begin … rollback`, so the files can't affect each other. Tests switch into the real application roles with `set local role` to check RLS and grants, check query plans with `explain (costs off)`, and use `pg_temp.assert_raises` with the exact SQLSTATE for constraint, privilege and business-rule errors. `scripts/bench.sh` does what a rolled-back test can't: it runs four genuinely concurrent sessions against the queue.

## Known limitations

- Claims are modelled on HMRC's Charities Online schedule but are not exported as its spreadsheet or XML.
- The Small Donations Scheme ignores the rules for community buildings and connected charities, and the £8,000 cap applies to the tax year of the claim period end.
- Gift Aid on sponsorship pages assumes the donor is the person paying and doesn't model "sponsor me" splits.
- Partitions are created ahead of time up to December 2026. A scheduled call to `ensure_donation_partitions()` (for example with pg_cron) should create future months. Until then, dates outside the range go into `donation_default`.
- There are no retail Gift Aid or Gift Aid on membership rules.

## Next steps

- A `supporter_giving_summary` table, maintained incrementally, to fix the cross-partition lookup.
- Export to the Charities Online format, with a validation report.
- A pg_cron schedule for partitions, materialised view refreshes and lease expiry.
- Detaching and archiving partitions older than seven years.

# 🎗 Charity Donations & Gift Aid Database

A PostgreSQL 17 database for a fundraising platform that several UK charities share. It records gifts exactly once, decides which ones qualify for Gift Aid and says why, and builds HMRC-style claims, including aggregated small gifts and the Small Donations Scheme cap. It also runs a Direct Debit queue that several workers can drain at once, keeps each charity's data separate with row-level security, and can erase a supporter's personal details while keeping the financial records HMRC needs. All of the logic is in SQL: migrations, PL/pgSQL functions, triggers, policies and SQL tests.

## 🏛 Architecture

```mermaid
flowchart LR
    App[Fundraising app<br/>set app.charity_id, app.user] -->|giving_fundraiser| Core
    Fin[Finance team] -->|giving_finance| Claims
    Worker[DD workers x N] -->|giving_worker| Queue
    subgraph Core[Supporters & gifts]
        S[(supporter<br/>tsvector + jsonb consent)]
        D[(donation<br/>monthly partitions)]
        I[(donation_intake<br/>idempotency keys)]
        G[(gift_aid_declaration<br/>EXCLUDE overlaps)]
    end
    subgraph Queue[Direct Debit]
        M[(mandate)] --> J[(collection_job<br/>SKIP LOCKED)]
    end
    subgraph Claims[Gift Aid]
        C[(gift_aid_claim + lines)]
        A[(gift_aid_adjustment)]
    end
    J -->|record_donation| D
    D -->|classify + build_gift_aid_claim<br/>advisory lock| C
    Core & Queue & Claims -.->|triggers| L[(audit_log<br/>append-only)]
    D --> MV[[campaign_daily<br/>materialised view]]
```

The design write-up is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer (database engineering) · **Stack:** SQL / PostgreSQL 17 (PL/pgSQL, row-level security, declarative partitioning, exclusion constraints with btree_gist, recursive CTEs, ROLLUP, materialised views, JSONB + GIN, full-text search, SKIP LOCKED, advisory locks), SQLFluff, SQL assertion tests

## 🧩 The problem

Gift Aid adds 25p to every £1 a UK taxpayer gives, but only when a lot of conditions hold. The donor needs a valid declaration covering the date of the gift. It must be their own money, not given through payroll giving, and any benefit they got back must be under HMRC's limits. The claim needs the donor's house number and postcode, and the gift has to be from the last four years. Small gifts can be grouped into lines of up to £1,000, and anonymous cash goes under a separate scheme capped at £8,000 a year. If any of this is wrong, the charity either leaves money unclaimed or has to repay it later.

The platform also has to be safe to run day to day. Card webhooks get retried, two finance staff might build a claim at the same moment, Direct Debit workers crash, and every charity must see only its own supporters.

## ✨ Features

- **Gift Aid eligibility, worked out in one set-based pass.** Each gift is marked eligible, ineligible (with the reason), or Small Donations Scheme. The rules cover declarations, benefit limits, payroll giving, the donor's own money, anonymous gifts and missing addresses.
- **Declarations that can't overlap.** An `EXCLUDE USING gist (supporter_id WITH =, covers WITH &&)` constraint enforces this. Backdating is limited to four years, cancelling trims the date range rather than deleting the declaration, and an oral declaration only counts once it has been confirmed in writing.
- **Claim building.** Gifts over £20 get a line each. Gifts of £20 or less are packed into £1,000 aggregated lines by a **recursive CTE**. Gifts older than four years are left out, the Small Donations Scheme stops at £8,000 using a running window total, and refunds of claimed gifts become negative adjustments that the next claim deducts. A **transaction-scoped advisory lock** for each charity means a gift can't be claimed twice.
- **Idempotent intake.** Idempotency keys live in their own table, because a unique constraint on a partitioned table has to include the partition key. A replay with the same key returns the original gift, and a changed amount is refused.
- **Monthly partitioning**, with a helper that creates any missing months, a default partition for stray dates, and indexes that cascade to every partition.
- **A Direct Debit queue.** Collections are scheduled idempotently, and workers claim jobs with `FOR UPDATE SKIP LOCKED`. Failures are retried with exponential back-off. BACS-style failure codes decide what happens: code 1 cancels the mandate, and code 2 (payer deceased) also flags the supporter so no one contacts the family. A worker can only complete a job it still holds, and jobs held by a crashed worker are put back on the queue after a timeout.
- **Row-level security** on every tenant table (`FORCE`, so the table owner is restricted too) with four least-privilege roles. The worker gets a separate policy that lets it see every charity. A security-barrier view puts a tenant filter in front of the materialised view, which can't have policies of its own.
- **Audit trail.** Triggers store only the columns that changed, as JSON, and record the application user. The log is append-only, enforced by a trigger. `supporter_as_of()` rebuilds a past state by replaying that history with a recursive CTE.
- **Reporting:** LYBUNT and SYBUNT lapsed donors (people who gave last year, or some earlier year, but not this year), measured against each charity's own financial year. Also new-donor retention by year of first gift, monthly giving streaks (gaps and islands), `ROLLUP` income summaries, team totals that include all sub-teams (recursive CTE, with cycle prevention), and a materialised view refreshed with `CONCURRENTLY`.
- **Privacy.** Ranked full-text search using `websearch_to_tsquery` and a GIN index, contact lists that check consent (JSONB `@>` with a `jsonb_path_ops` index), and erasure under UK GDPR that removes personal details but keeps the financial records and the claim lines HMRC requires.

## 🚀 Quick start

Prerequisites are PostgreSQL 17 binaries (no server needs to be running) and Python, used only for SQLFluff.

```bash
cd charity-gift-aid-database
pip install -r requirements.txt
sqlfluff lint db tests
PG_BIN=/path/to/postgresql/17/bin ./scripts/test.sh         # throwaway cluster, migrations, seed, 102 assertions
PG_BIN=/path/to/postgresql/17/bin ./scripts/bench.sh        # 60k supporters, ~390k gifts, timings below
```

Both scripts use `initdb` to create a temporary cluster in a temp folder and remove it afterwards.

## 📟 Example output

These are real results from the seeded data: three fictional charities, 60,000 supporters and 391,781 gifts from 2021 to 2025. Each charity built its claim up to 31 March 2025:

```
          charity           | claim_id | period_end | gift_aid_donations |    reclaim     | gasds_reclaim | lines | aggregated
----------------------------+----------+------------+--------------------+----------------+---------------+-------+------------
 Harbourlight Hospice Trust |        1 | 2025-03-31 | £4,804,002.00     | £1,201,000.50 | £1,998.50    | 20456 |        245
 Fellside Mountain Rescue   |        2 | 2025-03-31 | £5,281,815.00     | £1,320,453.75 | £2,000.00    | 20638 |        251
 Riverbank Food Network     |        3 | 2025-03-31 | £5,113,192.00     | £1,278,298.00 | £1,998.25    | 20898 |        249
```

Each claim's Small Donations Scheme reclaim is just under £2,000, which is 25% of the £8,000 cap. The cap stops at the last whole gift that fits.

These are the Gift Aid outcomes for the hospice, with reasons:

```
 gift_aid_status |                 reason                 | count
-----------------+----------------------------------------+-------
 claimed         |                                        | 40708
 ineligible      | no declaration covers the date         | 31316
 pending         |                                        | 18055      <- after the claim period
 ineligible      | payroll giving is already tax-relieved | 16399
 ineligible      | no address for claim                   |  9174
 gasds           |                                        |  7261      <- over the yearly cap, wait for next year
 ineligible      | anonymous                              |  2650
 eligible        |                                        |  2197      <- older than four years: unclaimable
 ineligible      | donor benefit over HMRC limit          |  1357
 ineligible      | not the donor's own money              |  1053
 gasds_claimed   |                                        |   519
```

`lapsed_supporters(1, '2025-11-29')` finds 5,049 LYBUNT supporters, who were worth **£991,624** last year. That is the obvious list for a reactivation appeal. `donor_retention(1)` shows second-year retention falling from 69% for the 2021 cohort to 29% for 2024, which is the kind of decline this report exists to catch.

`./scripts/bench.sh` on an Apple-silicon laptop records the best of five `EXPLAIN ANALYZE` runs, counting planning plus execution time:

```
query (plan + execute)                            no index    with index  speed-up
worker claim: next 50 queued jobs                 7.256 ms      0.268 ms       27x
supporter search: websearch 'okoro ls1'           7.845 ms      0.432 ms       18x
one supporter's history, all 84 months           29.196 ms     29.208 ms        1x
one supporter's history, last 12 months           7.623 ms      7.540 ms        1x

partition pruning, April 2025 total:
    ->  Seq Scan on donation_y2025m04 donation (actual rows=6556 loops=1)
  Execution Time: 0.554 ms

concurrency: 4 workers draining 2196 queued jobs, 25 at a time
  worker-1: 550   worker-2: 546   worker-3: 550   worker-4: 550
  claimed 2196, claimed twice 0, left queued 0
```

The last two rows show an honest result: the per-supporter index does not help. When a query doesn't filter on the partition key, PostgreSQL has to plan and probe all 84 monthly partitions. Planning alone takes about 17 ms, while execution takes about 0.6 ms. The ARCHITECTURE doc covers the fix: coarser yearly partitions, or a per-supporter summary table. The partial index on the queue and the GIN search index both pay off clearly, and four workers drained 2,196 jobs with no job claimed twice.

## 🏗 Project structure

```
charity-gift-aid-database/
├── db/
│   ├── migrations/
│   │   ├── V001__foundation.sql              # extensions, roles, tenant context, audit trigger
│   │   ├── V002__charities_and_supporters.sql# tenants, campaigns, supporters (tsvector, jsonb), team tree
│   │   ├── V003__gift_aid_declarations.sql   # daterange + EXCLUDE, make/cancel/covered
│   │   ├── V004__donations.sql               # partitioned donations, idempotent intake, eligibility
│   │   ├── V005__audit_triggers.sql          # audit wiring, append-only log, supporter_as_of()
│   │   ├── V006__direct_debit_queue.sql      # mandates, SKIP LOCKED queue, retries, lease expiry
│   │   ├── V007__gift_aid_claims.sql         # claim builder (recursive packing, GASDS cap), refunds
│   │   ├── V008__reporting.sql               # materialised view, LYBUNT, retention, streaks, ROLLUP, teams
│   │   ├── V009__row_level_security.sql      # policies, grants, worker policy, tenant view
│   │   └── V010__search_and_privacy.sql      # search, consent lists, GDPR erasure
│   └── seed.sql                              # seed_demo_data(n): deterministic synthetic charities
├── tests/                                    # 9 test files, 102 assertions, each in a rolled-back transaction
├── scripts/test.sh, scripts/bench.sh
├── docs/ARCHITECTURE.md
└── requirements.txt, .sqlfluff
```

## 🎯 Skills demonstrated

- **Using the database to enforce the rules:** CHECK constraints, composite foreign keys that stop rows crossing tenants, an exclusion constraint over date ranges, generated columns, and triggers that block cycles in the team tree and keep the audit log append-only.
- **Concurrency handled properly:** SKIP LOCKED job claiming, tested with four real concurrent sessions; an advisory lock that serialises claim building for each charity; idempotency with `ON CONFLICT DO NOTHING` and a check of the replayed request; and worker leases that expire.
- **Advanced SQL:** recursive CTEs (bin packing, tree roll-ups, audit replay), window functions (running caps, gaps and islands, row numbering), `ROLLUP` with `GROUPING()`, `FILTER` aggregates, `LATERAL` and JSONB.
- **Performance work with evidence:** partition pruning checked in the plan, partial and GIN indexes measured with and without, and a negative result explained rather than hidden.
- **Security and compliance:** forced row-level security, least-privilege roles, a security-barrier view, UK GDPR erasure balanced against HMRC's six-year record rule, and audit rows that name the person who made each change.
- **Testing a database like any other code:** migrations applied to a fresh cluster, every test file in its own rolled-back transaction, tests that switch into the real application roles, and plan assertions as regression tests.

## 🧪 Running tests

```bash
sqlfluff lint db tests                                   # zero violations
PG_BIN=/opt/homebrew/opt/postgresql@17/bin ./scripts/test.sh
# ... == test_rls.sql
#       ok - fundraiser sees own charity
#       ok - writing a row for another charity is blocked by the policy ...
# assertions passed: 102, failing test files: 0
```

## 📄 License

MIT. Harbourlight Hospice Trust, Fellside Mountain Rescue and Riverbank Food Network are fictional, and every supporter is synthetic. This is a portfolio project: it does not submit anything to HMRC and it is not tax advice.

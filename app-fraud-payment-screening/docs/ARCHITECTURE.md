# Architecture

## Overview

```mermaid
flowchart LR
    subgraph API["Screening.Api (ASP.NET Core minimal APIs)"]
        P["POST /payments<br/>Idempotency-Key"]
        C["/cases: assign, propose,<br/>approve, reject"]
        CL["POST /claims"]
        R["GET /reports/summary"]
    end
    subgraph App["Screening.Application"]
        PS[PaymentService<br/>validation]
        IN[("ScreeningInbox<br/>bounded Channel&lt;WorkItem&gt;")]
        W["ScreeningWorker<br/>(BackgroundService, single reader)"]
        SP["ScreeningProcessor<br/>batch + one transaction"]
        ST["ProfileStore<br/>profiles, fan-in, mule list"]
        CS[CaseService]
        CLS[ClaimService]
    end
    subgraph Domain["Screening.Domain (no I/O)"]
        COP[PayeeNameMatcher<br/>Confirmation of Payee]
        RE[RiskEngine<br/>explainable signals]
        RC[ReviewCase<br/>four-eyes state machine]
        RB[ReimbursementCalculator<br/>PSR APP rules]
    end
    DB[(SQLite, WAL<br/>EF Core migrations)]

    P --> PS --> IN --> W --> SP
    SP --> COP & RE
    SP <--> ST
    SP --> DB
    C --> CS --> RC
    CS --> DB
    CS -- "TrustPayee / MarkMule" --> IN
    CL --> CLS --> RB
    CLS --> DB
    R --> DB
```

A payment instruction from the online banking channel is validated, put on a bounded channel and awaited. A single
background worker drains the channel in batches, scores each payment against the customer's behaviour, opens a case
for anything it holds, and commits the whole batch in one transaction before answering every waiting request.

## Key decisions and trade-offs

### Single writer behind a bounded channel
*Chosen:* one `BackgroundService` owns all behaviour state (`ProfileStore`) and is the only code that writes payments.
Requests wait on a `TaskCompletionSource` for their own result.

*Why:* fraud signals are order-sensitive. "Fourth payment within an hour", "third rising payment to this payee" and
"five customers paid this account today" all depend on what happened just before. With a single writer those
counters are exact without locks, and idempotency is race-free: two retries with the same key can never both pass a
"does it exist?" check, because only one thread ever asks. The unique index on `(CustomerId, IdempotencyKey)` is a
backstop, not the mechanism.

*Rejected:* scoring in the request thread with per-customer locks. Simpler at first, but cross-customer signals (mule
fan-in) would need a global lock or would race, and SQLite would see many small competing write transactions.

*Cost:* one worker is a throughput ceiling. On this laptop it commits about 8,000 payments a second (see the
README); UK Faster Payments peaks are a few thousand a second across all banks, so a single bank's screening is well
inside that. Scaling out would mean partitioning by customer, which breaks cross-customer fan-in (see limitations).

### Batch commits
The worker takes up to `MaxBatch` waiting items and commits them together. SQLite's cost is the commit, not the insert:
batch 1 gives ~2,200/s, batch 64 ~7,900/s. The price is latency for the unlucky first item in a batch (p99 batch commit
37 ms at 64). 64 is the default; it is configuration.

### Back-pressure, not unbounded queues
The channel is bounded (`QueueCapacity`, default 1,000) with `FullMode = Wait`. If the worker falls behind, producers
wait up to `EnqueueTimeout` and then get **503 with Retry-After**. Memory cannot grow without limit, and the channel
retries rather than the bank silently dropping or silently releasing payments.

### Failure handling
If a batch's commit fails, every request in it gets an error and the in-memory store is **reset and rebuilt from the
database** before the next batch. Memory was updated before the commit, so after a failure it could be ahead of the
database; rebuilding is slower than undoing individual changes but cannot be wrong.

### Transparent rules instead of a model
Each rule adds named points (`COP_NO_MATCH +35`, `MULE_FAN_IN +30` …) and the total picks Release, Hold or Block.
UK banks must explain to customers, the Financial Ombudsman and the PSR why a payment was stopped, and analysts need
reasons they can read. A model trained on the synthetic labels would score better on synthetic data and prove nothing.
The evaluation harness (`Evaluator`) is in place so a model could be compared against these rules on the same stream.

### Fan-in counts only new relationships to personal accounts
The first version counted every distinct sender in 24 hours. The evaluation showed it held **15.8%** of all payments,
95% of the false positives coming from that one rule: utility companies and letting agents are paid by thousands of
customers. Counting only *first-time* payers, and skipping accounts the directory says are businesses, brought the
hold rate to **1.0%** with no loss of recall. That finding is the reason the false-positive breakdown is in the bench.

### Maker-checker in the domain, roles at the edge
Roles (`channel`, `analyst`, `senior`, `auditor`) are ASP.NET Core authorisation policies. The rule that the person
who proposes an outcome may not approve it lives in `ReviewCase`, so it holds whichever API or job calls it, and a
senior who proposes must still find a second senior. Cases carry a version; a stale version is a 409.

### Feedback goes through the channel
Releasing a case trusts the payee; confirming fraud puts the account on the mule list. `CaseService` does not touch the
store directly (that would break the single-writer rule); it posts `TrustPayeeWork` or `MarkMuleWork` to the same
channel, so the change lands in order with the payments around it. The mule flag is also written to the database so a
restart keeps it.

### Money and time
Money is `long` pence (`Money`), never `double`. Times are `DateTimeOffset` stored as UTC ticks (SQLite cannot compare
offset strings). The night-time rule converts to `Europe/London`, so BST is handled.

## Reimbursement rules modelled
From the PSR's APP scam reimbursement requirement (in force 7 October 2024): Faster Payments and CHAPS only, not to the
customer's own account, claim within 13 months of the last payment, cap £85,000, optional excess up to £100 not
applied to vulnerable customers, consumer standard of caution (gross negligence) not applied to vulnerable customers,
cost split 50:50 between sending and receiving banks, receiving share pro rata across receiving banks, decision within
5 business days.

## Known limitations
- **Synthetic data.** Every number in the README comes from a generator I wrote, with scam shapes based on public UK
  Finance typologies. Real scams adapt to rules; real recall would be lower.
- **Perfect feedback in the evaluation.** The "with feedback" rows assume analysts always reach the right outcome.
  The "no analyst feedback" row is the honest lower bound.
- **Single node.** The behaviour store is in memory in one process. A second instance would need a partitioned store
  (by customer) plus a shared fan-in counter, for example Redis sorted sets.
- **The CoP directory is local.** The real Confirmation of Payee service is a network call to the receiving bank with
  its own latency and outages; here it is a table lookup.
- **Bank holidays** are not excluded from the 5-business-day decision deadline.
- **Partial reimbursement** for a customer who met the standard of caution only in part is not modelled.

## Next steps
- Add a stop-the-clock state for claims that need more information (the rules allow up to 35 business days).
- Shadow-score a gradient-boosted model beside the rules using the existing `Evaluator`.
- Export the worker's `Meter` (`screening.batch.size`, `screening.payments`) through OpenTelemetry.

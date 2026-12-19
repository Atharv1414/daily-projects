# Architecture and design notes

## Layers

```
HTTP (FastAPI routers)  ->  deps.py (API key, session, clock, idempotency)
        |
        v
services.Billing        ->  money.py (pence, proration, VAT)   periods.py (anchored months)
        |                   gateway.py (PaymentGateway protocol + FakeGateway)
        v                   webhooks.py (HMAC signing)
SQLAlchemy models       ->  SQLite (CHECK constraints, partial unique indexes)
```

Routers translate HTTP to service calls and own the transaction (`session.commit()`); the service
layer only flushes. A `DomainError` raised anywhere rolls the whole request back, so a failed
plan change never leaves a half-written invoice.

## Subscription state machine

```mermaid
stateDiagram-v2
    [*] --> trialing: plan has a trial
    [*] --> active: first invoice paid
    [*] --> past_due: first payment declined
    trialing --> active: trial ends, invoice paid
    trialing --> past_due: trial ends, payment declined
    active --> past_due: renewal declined
    past_due --> active: retry or manual payment succeeds
    past_due --> canceled: final retry fails (invoice uncollectible)
    active --> canceled: cancel now, or period ends with cancel_at_period_end
    trialing --> canceled: cancel
    canceled --> [*]
```

## Billing rules

| Rule | Implementation |
|---|---|
| Money | Integer pence everywhere. `Decimal` with `ROUND_HALF_UP` only where a fraction appears (proration, VAT) |
| Billing periods | Billed in advance. Each subscription stores an `anchor_day`; 31 Jan renews 28 Feb, then 31 Mar, never drifting to the 28th |
| Trials | Trial is the first period (no invoice). The paid period anchors on the trial end date |
| Proration | `credit = -round(old × remaining / period_days)`, `charge = round(new × remaining / period_days)`. A positive net is invoiced now; a negative net becomes account credit |
| Account credit | Stored ex-VAT on the customer and applied to the next invoice before VAT is calculated |
| VAT | 20% for `GB` customers. Other countries are treated as outside the scope of UK VAT (see limitations) |
| Dunning | After a decline, retry 3, 5 and 7 days later (days 3, 8 and 15). Fourth failure: invoice `uncollectible`, subscription `canceled` with reason `payment_failed` |
| Manual payment | `POST /invoices/{id}/pay` after a card update. A decline there returns 402 and leaves the retry schedule alone |
| Cancellation | Cancelling (now, at period end, or after a final failed payment) stops automatic retries on any invoice still open. It stays `open`, counts as outstanding and can still be paid with `POST /invoices/{id}/pay` |
| Plan changes | Same interval only; blocked while `past_due` (the old period is not paid for, so a credit would be wrong) |
| Invoice numbers | Sequential per year: `INV-2026-000001` |

## Billing run

`POST /billing/run` is designed to be called by a scheduler (cron, Cloud Scheduler, a Kubernetes
CronJob). It processes due work **one date at a time**: the earliest period end or retry date
not after `as_of`, then the next. A run that missed a week therefore catches up in the same order
a daily run would have, and its retries land on the dates the schedule promised, not on the day
the run happened. Running it twice for the same date does nothing the second time, and a partial
unique index on `(subscription_id, period_start)` for cycle invoices makes double-billing a
period impossible even if two runs overlap.

## Reliability

* **Idempotency keys** on `POST /subscriptions` and `POST /subscriptions/{id}/change-plan`. The
  response is stored with a SHA-256 hash of the body; a retry replays it (`Idempotent-Replayed:
  true`) and a reused key with a different body is rejected with 422.
* **Database backstops** for rules the service checks first: one live subscription per customer
  (partial unique index), invoice totals that add up (`CHECK total = subtotal - credit + vat`),
  non-negative credit balances. A race that slips past the service check becomes a 409.
* **Signed events.** Every state change writes an append-only event with a
  `t=<id>,v1=<hmac-sha256>` signature over `"<id>.<payload>"`. `webhooks.verify` is the receiver's
  side, using a constant-time comparison.

## Limitations and next steps

* VAT is simplified: real B2B supplies to the EU use the reverse charge and need VAT-number
  validation; US sales tax is ignored.
* Plan changes between monthly and annual billing are refused rather than prorated across intervals.
* Events are stored for polling (`GET /events?after_id=`); a production system would also push them
  to subscriber URLs with retries (an outbox worker).
* SQLite is fine for one instance. On PostgreSQL the billing run would take `SELECT … FOR UPDATE
  SKIP LOCKED` batches so several workers can share it.

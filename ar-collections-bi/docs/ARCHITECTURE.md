# Architecture

## Model

```text
                      dim_date (role-playing: invoice, due, payment, write-off, snapshot)
                         │
dim_collector ── dim_customer ──┬── fact_invoice ◄── fact_payment
                                │       (transaction)    (transaction)
                                │
                                ├── fact_ar_snapshot ──── dim_ageing_bucket
                                │   (invoice × month end, periodic snapshot)
                                │
                                └── fact_ar_customer_month
                                    (customer × month end, periodic snapshot)
```

| Table | Type | Grain | Key measures |
|---|---|---|---|
| `fact_invoice` | transaction fact | one sales invoice | amount, due date, dispute flag and reason, write-off amount and date |
| `fact_payment` | transaction fact | one cash receipt allocated to one invoice | amount, payment date, method |
| `fact_ar_snapshot` | periodic snapshot (built in SQL) | one open invoice at one month end | balance, days past due, ageing bucket |
| `fact_ar_customer_month` | periodic snapshot (built in SQL) | one customer at one month end | invoiced, collected, written off, closing, current, overdue, 90+, disputed |

Dimensions: `dim_date` (keyed on the date, month end flag, UK fiscal year from April),
`dim_customer` (segment, region, terms, credit limit, risk band, assigned collector),
`dim_collector`, and `dim_ageing_bucket` (a banding dimension). `etl_batch` records the seed,
the reporting start and the as-of date.

## Data flow

```mermaid
flowchart LR
    GEN[Seeded generator] --> LOAD[Load in FK order<br/>sql/schema.sql]
    LOAD --> TX[fact_invoice · fact_payment<br/>+ 4 dimensions]
    TX --> SNAP[sql/marts/01<br/>fact_ar_snapshot]
    SNAP --> CM[sql/marts/02<br/>fact_ar_customer_month]
    TX --> CM
    CM --> KPI[v_ar_kpi_monthly<br/>GROUPING SETS]
    SNAP --> AGE[v_ageing_monthly]
    TX --> LIFE[v_invoice_lifecycle]
    LIFE --> RISK[v_customer_risk] & BEH[v_payment_behaviour] & DISP[v_dispute_pareto]
    KPI --> SC[v_collector_scorecard]
    KPI & AGE & RISK --> DASH[Offline dashboard]
    KPI & AGE & BEH & SC & DISP --> PNG[PNG charts]
    KPI & AGE & SNAP --> DQ[10 reconciliation checks]
```

## Design decisions

**Balances are rebuilt from transactions, not stored.** The source system only knows today's
balance. The snapshot mart replays every invoice, payment and write-off up to each month end,
so the ageing for, say, June 2026 is what the ledger said *on 30 June*, even for invoices
paid since. That makes history reproducible and lets DSO and CEI be trended properly.

**Two snapshot grains.** The invoice-level snapshot is needed for ageing and disputes. The
customer-month snapshot holds only additive numbers (flows and balances), so every KPI is
`SUM(...)` then divide, at any level. A grid (every customer × every month) means a
customer with no activity in a month still has a row, so `LAG` for opening balance never
skips a month.

**One governed KPI view for every slice.** `v_ar_kpi_monthly` uses `GROUPING SETS` to roll the
customer-month fact up to the whole business, each region, each segment and each collector in
one pass. `dimension` and `member` identify the slice. DSO, CEI and the percentages are
calculated once, after the roll-up, so a region's DSO is value-weighted, never an average of
customer DSOs. The dashboard and CLI read only this view.

**Ageing bands are data.** `dim_ageing_bucket` holds the min and max days past due for each
band and is joined with `BETWEEN`. A quality check proves the bands do not overlap. Moving to
0-15/16-30 bands is a data change.

**Settlement with a running total.** `v_invoice_lifecycle` finds the date an invoice was paid in
full with a running `SUM` over its payments and `QUALIFY ROW_NUMBER() = 1`. Partly paid
invoices are not counted as settled, so days-to-pay is not flattered by part payments.

**Reconciliation is part of the build.** `ar-bi build` exits non-zero if any check fails. The
checks include the AR roll-forward (opening + invoiced − collected − written off = closing) for
every slice and month, slices summing to the total, ageing summing to closing AR, and an
independent pandas recalculation of the latest balance that shares no SQL with the marts.

**Offline single-file dashboard.** Python builds one JSON payload (all slices, all months) and
embeds it, with Plotly.js, in `dashboard/index.html`. A small script redraws the tiles,
charts and worklist when the view changes. There is no server, CDN or credential, so the file
can be emailed or put on SharePoint. Logic lives in `build_payload`, which is unit-tested.

## Trade-offs and limitations

- **Synthetic data.** The ledger is generated with deliberate effects (see
  `data_generator.py`). Findings show the analysis works; they are not real-world results.
- **Payments are pre-allocated.** Real ledgers have unallocated cash and credit notes. Adding
  them would need a `fact_credit_note` and an "on account" balance in the snapshot.
- **Static customer attributes.** Collector and credit limit are type 1. If accounts move
  between collectors, `dim_customer` should become SCD type 2 so history stays with the
  collector who owned the account at the time.
- **Full rebuild.** The snapshot is rebuilt every run (about 2 seconds here). At scale, only the
  newest month end would be appended, because closed months do not change.
- **CEI treats write-offs as collected**, which is the standard formula; write-offs are shown
  separately so they cannot hide inside a good CEI.

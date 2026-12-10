# KPI definitions

Generated from `src/ar_collections_bi/metrics.py` by `ar-bi docs`. Do not edit by hand.

All KPIs are calculated at month end in `sql/views/02_v_ar_kpi_monthly.sql` after rolling up the customer-month fact, so every slice (region, segment, collector) is value-weighted.

| KPI | Definition | Formula | Green | Amber | Better |
|---|---|---|---|---|---|
| Accounts receivable | Total unpaid invoice balances at month end, after cash received and write-offs. | `SUM(balance) at month end` | - | - | - |
| Cash collected | Customer receipts allocated to invoices during the month. | `SUM(fact_payment.amount) in month` | - | - | - |
| DSO (3-month) | Days sales outstanding: how many days of recent credit sales are still unpaid. | `closing AR / invoiced in last 3 months x days in those 3 months` | ≤ 58 | ≤ 62 | lower |
| Average days delinquent | The part of DSO caused by late payment: DSO minus best possible DSO (current AR only). | `DSO - (current AR / invoiced in last 3 months x days)` | ≤ 12 | ≤ 15 | lower |
| Collection effectiveness (CEI) | Share of the collectable balance (opening AR plus new invoices, less what is not yet due) that was cleared in the month. | `(opening AR + invoiced - closing AR) / (opening AR + invoiced - current AR) x 100` | ≥ 72 | ≥ 68 | higher |
| Overdue AR % | Share of month-end AR that is past its due date. | `SUM(balance WHERE days past due > 0) / SUM(balance) x 100` | ≤ 20 | ≤ 25 | lower |
| AR over 90 days % | Share of month-end AR more than 90 days past due: the main bad-debt risk. | `SUM(balance WHERE days past due > 90) / SUM(balance) x 100` | ≤ 1 | ≤ 2 | lower |
| Disputed AR % | Share of month-end AR on invoices the customer has disputed. | `SUM(balance WHERE invoice disputed) / SUM(balance) x 100` | ≤ 7 | ≤ 10 | lower |

Anything worse than amber is red. Units: days, percent, or pounds sterling.

## Notes

- **DSO** uses the 3-month average-sales method, so a single big invoicing month does not swing it. Days are the actual calendar days in the three months.
- **Best possible DSO** counts only balances that are not yet due. It is what DSO would be if every customer paid exactly on terms; the gap is **average days delinquent**.
- **CEI** treats write-offs as cleared balance, which is the standard definition; write-offs are reported separately so they cannot hide inside a good CEI.
- Ageing buckets come from `dim_ageing_bucket` (Current, 1-30, 31-60, 61-90, 90+ days past due) joined on a range, so changing a band is a data change, not a code change.

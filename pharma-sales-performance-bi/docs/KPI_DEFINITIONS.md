# KPI definitions

Every KPI is computed in SQL from `v_account_month` (one row per hospital account per month), so the
dashboard, the Excel pack and the findings all share one definition. Ratios are always recomputed from
summed numerators and denominators, never averaged across regions or accounts.

**Reporting period.** Year to date (YTD) runs from January to the latest loaded month (`v_reporting_period`);
the comparison is the same months of the previous year.

| KPI | Definition | Source | Notes |
|---|---|---|---|
| Net sales YTD | Σ `fact_sales.net_sales` in the YTD months | ex-factory sales | Net of the account's contract discount |
| Net sales growth | Net sales YTD ÷ net sales same months last year − 1 | `fact_sales` | |
| Target attainment | Net sales YTD ÷ Σ `fact_region_target.target_net_sales` for the same months | targets | Targets are set by **region**, so attainment is not shown for segment or account filters |
| Market share | Our units YTD ÷ class units YTD (all brands in the treatment class) | `fact_market_units` | Unit share, not value share: competitor net prices are not known |
| Penetration | Active patients on our brand ÷ eligible patients, at the **latest month** | `fact_patients` | A stock measure, so it is not summed over months |
| New patient starts | Σ `new_starts` YTD | `fact_patients` | Patients starting our brand, including switches in |
| Stops | Σ `stops` YTD | `fact_patients` | Discontinuations and switches out |
| Net patient adds | New starts − stops | `fact_patients` | Negative means the patient base is shrinking |
| Stop-to-start ratio | Stops ÷ new starts (account level) | `fact_patients` | Above 1 is a persistence warning |
| Calls per eligible patient | Field calls YTD ÷ eligible patients at the latest month | `fact_field_calls` | Field effort relative to the size of the opportunity |
| Starts per 10 calls | New starts YTD ÷ calls YTD × 10 | both | A simple call-productivity ratio, not a causal estimate |
| Untreated opportunity | Eligible patients − active patients on our brand (latest month) | `fact_patients` | Includes patients on competitor brands and untreated patients |
| Share change (pts) | Share in the last 3 months − share in Q1 of the current year | `fact_market_units` | Account scorecard only |

## Caveats

- Eligible patient numbers would come from an epidemiology model in practice; here they are simulated.
- Calls and starts move together partly because large accounts get more calls. Starts per call is a
  prompt for a conversation with the field team, not proof that calls cause starts.

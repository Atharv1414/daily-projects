# 🧠 NHS Epilepsy Prescribing: Market Insights

A commercial market analysis of epilepsy medicines in England, built on **real NHS data**: three years of
the NHSBSA English Prescribing Dataset (July 2022 to June 2025, 67,354 rows covering every antiepileptic
prescribed in primary care, by ICB). It answers the questions a brand team asks a commercial business
analyst, and delivers the answers the way they would expect them: a stakeholder workbook, four charts and a
one-page insights memo with recommendations.

![Brivaracetam share of SV2A prescribing by ICB](docs/images/icb_sv2a_share.png)

## 🧩 Business questions

A brand team for an epilepsy portfolio asked:

1. How big is the epilepsy market in England, and which molecules are growing?
2. Where is a newer SV2A option (brivaracetam) being adopted, and where is it lagging behind levetiracetam?
3. Which ICBs are the biggest opportunities, and why might share be low there?
4. What happens to cost per item when generics arrive, and what does that mean for forecasting?

The full brief, scope and KPI definitions are in [docs/BRIEF.md](docs/BRIEF.md).

## 📊 What the data shows

From [docs/INSIGHTS.md](docs/INSIGHTS.md), generated from the data by `epilepsy-market memo`:

- **15.1 million epilepsy items** in the year to June 2025, up **2.9%**, costing **£234 million**.
- **Growth is in newer options**: brivaracetam items **+39%**, cenobamate **+115%**. Brivaracetam is 1.0% of
  items but 8.0% of cost.
- **Uptake varies 18-fold by ICB**: brivaracetam's share of SV2A prescribing is **12.7% in Devon** and
  **0.7% in Northamptonshire** (England 4.6%). All seven South West ICBs are above the England level.
- **20 ICBs are under-penetrated** (below England share and gaining slowly). Closing the gap would mean about
  **41,000 more items a year (about £5.0 million)**, a sizing rather than a forecast.
- **Price erosion**: lacosamide's cost per item fell **70% (£80 to £24)**, about **£16.5 million** less in the
  latest year. Zonisamide and eslicarbazepine fell too, while brivaracetam, perampanel and cenobamate held
  their price.

| | |
|---|---|
| ![Newer options trend](docs/images/newer_options_trend.png) | ![Price erosion](docs/images/price_erosion.png) |

![Opportunity matrix](docs/images/opportunity_matrix.png)

## 🗂 Deliverables

| Deliverable | For whom | Where |
|---|---|---|
| Stakeholder workbook: summary KPIs, molecule table, price erosion, ICB opportunity table with heat map, data checks | Brand and sales managers | [reports/epilepsy_market_pack.xlsx](reports/epilepsy_market_pack.xlsx) |
| Insights memo with recommendations and caveats | Brand lead, leadership | [docs/INSIGHTS.md](docs/INSIGHTS.md) |
| Four charts | Slides | [docs/images/](docs/images/) |
| Brief, scope and KPI definitions | Everyone | [docs/BRIEF.md](docs/BRIEF.md) |
| Data dictionary and data lineage | Analysts | [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) |
| Interview notes | Me | [docs/INTERVIEW.md](docs/INTERVIEW.md) |

## 🔎 Analyst decisions worth knowing

- **Market definition.** BNF section 4.8.1 holds every antiepileptic, but gabapentin, pregabalin and
  clonazepam are mostly prescribed for pain or anxiety. Including them would make them the two biggest
  "epilepsy" medicines, so they are excluded.
- **Brand-name prescribing is not brand dispensing.** The BNF code records how a prescription was written. A
  molecule still under patent can be prescribed by its generic name and dispensed as the brand, so "share of
  generic-name prescribing" says nothing about generic competition. Cost per item does, which is why price
  erosion is measured on cost.
- **Like-for-like comparison.** Brivaracetam is compared with levetiracetam (same class, SV2A) rather than with
  the whole market, so a large ICB does not look better just because it is large.
- **Moving annual totals (MAT).** Year-on-year comparisons use rolling 12-month totals to remove seasonality
  and one-off monthly swings.
- **Sizing, not forecasting.** "Items to England share" says how big the gap is. Whether it can be closed
  depends on formulary status and clinical pathways, which the data cannot see.

## 🏛 How it works

```mermaid
flowchart LR
    API[NHSBSA open data API<br/>English Prescribing Data] -->|SQL per month:<br/>BNF 4.8.1 by ICB x molecule| CSV[data/*.csv.gz<br/>67k rows, committed]
    CSV --> DQ[5 data quality checks]
    DQ --> MET[metrics.py<br/>market definition, MAT,<br/>shares, price erosion, ICB segments]
    MET --> XL[Excel workbook]
    MET --> PNG[Charts]
    MET --> MEMO[Insights memo]
```

## 🚀 Run it

```bash
pip install -e ".[dev]"
epilepsy-market check     # data quality checks
epilepsy-market all       # charts, workbook and memo
epilepsy-market memo      # print the memo
python -m epilepsy_market.fetch --start 202207 --end 202506   # refresh from the NHSBSA API (about 1 minute)
pytest                    # 9 tests: metric logic on hand-made data, and reconciliation on the real data
```

## ⚠️ Limits

- England primary care only: no hospital prescribing (where newer options are usually started), and no Wales,
  Scotland, Northern Ireland or Ireland. A UK and Ireland view would add Public Health Scotland, the NI
  Business Services Organisation and the Irish HSE's PCRS data.
- Items are not patients, and pack-size changes move items without moving patients.
- Several molecules have non-epilepsy uses; the data has no indication field.
- This is an independent analysis of public data for a portfolio. It is not produced by or for any
  pharmaceutical company.

Data: NHS Business Services Authority, English Prescribing Dataset, Open Government Licence v3.0.

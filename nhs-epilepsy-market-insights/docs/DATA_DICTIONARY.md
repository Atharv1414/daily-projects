# Data dictionary

**Source:** NHS Business Services Authority (NHSBSA), *English Prescribing Dataset (EPD)*, one table per
month on https://opendata.nhsbsa.net. Open Government Licence v3.0. Each source row is one presentation
prescribed by one GP practice in one month.

**Extract:** `src/epilepsy_market/fetch.py` runs one SQL query per month against the portal's
`datastore_search_sql` endpoint, filtered to BNF chemical substances starting `040801` (section 4.8.1,
control of epilepsy) and aggregated to the columns below. Result: `data/epd_antiepileptics_icb.csv.gz`.

| Column | Type | Meaning | Source field |
|---|---|---|---|
| `year_month` | int | Month, `YYYYMM` | `YEAR_MONTH` |
| `region` | text | NHS England region; `UNIDENTIFIED` for prescriptions with no identifiable practice | `REGIONAL_OFFICE_NAME` |
| `icb_code` | text | Integrated care board code (`-` when unidentified) | `ICB_CODE` |
| `icb_name` | text | ICB name, cut at 40 characters by the source | `ICB_NAME` |
| `molecule` | text | Chemical substance | `CHEMICAL_SUBSTANCE_BNF_DESCR` |
| `product_type` | text | `generic` when the BNF product code (characters 10-11) is `AA`, meaning prescribed by generic name; otherwise `brand` (prescribed by brand name) | derived from `BNF_CODE` |
| `items` | int | Prescription items | `sum(ITEMS)` |
| `quantity` | number | Total quantity (tablets, ml, ...) | `sum(TOTAL_QUANTITY)` |
| `actual_cost` | number (£) | Actual cost to the NHS | `sum(ACTUAL_COST)` |
| `nic` | number (£) | Net ingredient cost (list price) | `sum(NIC)` |

## Checks run before reporting

| Check | Why |
|---|---|
| Every month present | A missing month would understate a MAT |
| 42 ICBs every month | A missing ICB would distort shares |
| No negative items or costs | Catches extract errors |
| Unidentified items under 1% | Unidentified items cannot be placed on the map |
| No duplicate rows | Catches double loads |

## Known quirks

- **`product_type` is about prescribing, not dispensing.** See the README.
- **ICB names are truncated** at 40 characters; six are restored to their full names in the outputs.
- **Gabapentin, pregabalin and clonazepam** are in the file but excluded from the epilepsy market.

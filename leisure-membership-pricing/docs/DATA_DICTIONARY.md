# Data dictionary

All three extracts are synthetic, produced by `datagen.py` with a fixed seed. `data/` holds a small
sample (`pricing-review sample`); `pricing-review export` writes the full set to `output/`.

## membership_spells.csv (CRM export, raw)

One row per member per tier. A tier change ends one spell and starts another.

| Column | Type | Description | Known faults |
|---|---|---|---|
| `spell_id` | text | Spell reference, `SP000001` | Repeated on duplicate rows |
| `member_id` | text | Member number; staff test accounts start `TEST` | Test accounts |
| `centre` | text | One of six centres | Case, spaces and abbreviations (`Stanbury X`, `Marrowfield LC`) |
| `tier` | text | `Off Peak`, `Standard`, `Premium`, `Concession` | Variants (`OFF-PEAK`, `Conc.`), some blank |
| `start_date` | DD/MM/YYYY | First day billed in this tier | Swapped with end date on a few rows |
| `end_date` | DD/MM/YYYY | Last day of the last month billed; blank if active | |
| `end_reason` | text | `Left`, `Changed tier`, or blank if active | |

## price_list.csv

| Column | Type | Description |
|---|---|---|
| `centre` | text | Centre |
| `tier` | text | `off_peak`, `standard`, `premium`, `concession` |
| `effective_from` | date | Date the price applies from |
| `monthly_price` | GBP | Direct debit price a month |

## turnstile_swipes.csv

Gym entries for June 2026.

| Column | Type | Description |
|---|---|---|
| `centre` | text | Centre |
| `tier` | text | Member's tier at the time of the swipe |
| `day_type` | text | `weekday` or `weekend` |
| `hour` | int | Hour of entry, 6 to 21 |
| `visits` | int | Entries in that hour over the month |

## Derived tables

| Table | Grain | Built by |
|---|---|---|
| Clean spells | spell | `cleaning.clean_spells` |
| Monthly panel | centre × tier × month: `members`, `joiners`, `leavers`, `downgrades` | `panel.monthly_panel` |
| Visit rates | centre × tier × day type × hour: visits per member per day | `capacity.visit_rates` |
| Utilisation | centre × day type × hour: people ÷ capacity | `capacity.utilisation` |

## KPI definitions

| KPI | Formula |
|---|---|
| Monthly churn | `leavers ÷ members` (members live at any point in the month) |
| Joiner rate | `joiners ÷ members` (first ever spell started that month) |
| Trade-down rate | Standard spells ended by `Changed tier` ÷ Standard members |
| Utilisation | Σ over tiers (visit rate × members) ÷ gym capacity |
| Price elasticity of churn | (churn ratio − 1) ÷ relative price change |

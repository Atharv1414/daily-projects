# Brief, scope and KPI definitions

## The request

> "We need a clear view of the epilepsy market in England ahead of next year's planning: which molecules are
> growing, where our newer SV2A option is being used, and where we should focus the field team and market
> access. Something we can share with the regional managers."
> Brand lead, epilepsy (fictional stakeholder)

## Stakeholders

| Stakeholder | What they need | How it is delivered |
|---|---|---|
| Brand lead | Market size, growth, share trends, the story for planning | Insights memo, Summary sheet |
| Regional sales managers | Which ICBs to prioritise, and how their ICBs compare | ICB opportunity sheet with heat map |
| Market access | Where low share may be a formulary or pathway issue | Under-penetrated list and the caveats |
| Finance / forecasting | How fast prices fall after generic entry | Price erosion sheet and chart |

## Questions turned into analysis

| Business question | Analysis | Output |
|---|---|---|
| How big is the market, and what is growing? | Items, cost and growth by molecule, MAT vs MAT | Molecules sheet, trend chart |
| Where is the newer SV2A option adopted? | Brivaracetam share of (levetiracetam + brivaracetam) by ICB | ICB chart |
| Where are the opportunities? | Share vs change in share, with the gap to the England share | Opportunity matrix, segment column |
| What does generic entry do to price? | Cost per item, first 3 vs last 3 months | Price erosion chart and sheet |

## Scope

- **In:** NHS primary care prescriptions dispensed in the community in England, BNF section 4.8.1,
  July 2022 to June 2025, by ICB (ICBs were created in July 2022, so the geography is stable throughout).
- **Out:** hospital prescribing, private prescriptions, Wales, Scotland, Northern Ireland, Ireland; patient
  counts; indication.

## KPI definitions

| KPI | Definition |
|---|---|
| Items | Prescription items dispensed. One item can be any quantity. |
| Actual cost | NHSBSA actual cost: what the NHS paid, after discounts, before dispensing fees. |
| MAT | Moving annual total: the sum of the 12 months ending in the stated month. |
| Items growth | Items, latest MAT / previous MAT − 1. |
| Share of market | Molecule items / all epilepsy-market items, same MAT. |
| Share change (pts) | Difference between two shares, in percentage points. |
| Cost per item | Actual cost / items. |
| Brivaracetam share of SV2A | Brivaracetam items / (brivaracetam + levetiracetam items). |
| Items to England share | max(0, England share − ICB share) × ICB SV2A items: the size of the gap. |
| Segment | Leading: at or above England share and gaining at least the median. Catching up: below England, gaining at least the median. Established, slowing: above England, gaining less. Under-penetrated: below England and gaining less. |
| Price erosion | Cost per item, last 3 months / first 3 months − 1. |

## Acceptance criteria

- Given the data refresh, when `epilepsy-market check` runs, then every month is present, all 42 ICBs report
  every month, and there are no duplicates or negative values.
- Given the ICB opportunity table, when its SV2A items are summed, then they equal the England SV2A items for
  the same MAT (excluding unidentified prescribers).
- Given any number in the memo, when the memo is regenerated from the same data, then the number is the same:
  no figure is typed by hand.

# Interview notes: NHS Epilepsy Prescribing Market Insights

## 30-second version

"I analysed three years of real NHS prescribing data for every epilepsy medicine in England, about 67,000
rows by ICB, to answer the questions a brand team would ask: what's growing, where a newer option is being
adopted, and where the opportunities are. Brivaracetam's share of its class varies 18-fold between ICBs, from
0.7% to 12.7%, and closing the gap in the lagging ICBs is worth about 41,000 items a year. I delivered it as
an Excel pack for regional managers and a one-page memo with recommendations."

## STAR

- **Situation:** A brand team needs a market view for planning. NHS prescribing data is public but large and
  messy: one row per GP practice per product per month.
- **Task:** Define the market, find growth and regional variation, size the opportunity, and present it to
  non-technical stakeholders.
- **Action:** Pulled 36 months from the NHSBSA API with SQL, aggregated to ICB level. Defined the market
  (excluding gabapentinoids). Built moving-annual-total comparisons, a like-for-like class share (SV2A), an
  opportunity matrix and a price-erosion analysis. Ran data quality checks first, and generated every number
  in the memo from code so nothing was typed by hand.
- **Result:** Four clear findings, a prioritised list of 20 under-penetrated ICBs, and the insight that
  lacosamide's cost per item fell 70% after generics, which matters for any forecast near loss of
  exclusivity.

## Questions you may be asked

**Why exclude gabapentin and pregabalin?** They sit in the same BNF section but are mostly prescribed for
pain and anxiety. Left in, they would be the two biggest "epilepsy" medicines and drown out the real story.
I stated the exclusion and kept the others (like lamotrigine, also used in bipolar disorder) with a caveat.

**What was the most surprising thing in the data?** The brand/generic flag. I expected it to show generic
competition, but brivaracetam showed mostly "generic". The flag records how the prescription was written, not
what was dispensed. So I switched to cost per item to measure generic competition.

**Why compare brivaracetam with levetiracetam rather than with the whole market?** They are the same class
(SV2A), so the share of that class is a like-for-like measure of adoption. It also stops big ICBs looking
better just because they are big.

**Is the £5 million a forecast?** No, it's a sizing of the gap. A low share might be because of a formulary
decision or a hospital pathway, and the response to that is market access, not more sales calls. I said so
in the memo.

**What would you do next?** Add hospital data and the other UK nations and Ireland (Public Health Scotland,
NI BSO, HSE PCRS) for a true UK and Ireland view; join ICB formulary status; and talk to the South West team
to understand what drives their higher use.

**How did you make sure the numbers were right?** Five data quality checks run before anything is reported,
tests that check the metric logic on small hand-made data, and a reconciliation test that the ICB table adds
up to the England total.

## Skills this shows (match to the job description)

- Data interpretation: market definition, MAT, share and growth, price erosion.
- Gathering insights for stakeholders: brief, stakeholder table, recommendations.
- Preparing reports: Excel pack with summary, filters, heat map and data checks.
- Data-driven decisions: prioritised ICB list and the "sizing, not forecast" framing.
- Tools: SQL, Python (pandas), Excel, data visualisation.

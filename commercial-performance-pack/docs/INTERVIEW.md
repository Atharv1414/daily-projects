# Interview notes: UK & Ireland Commercial Performance Pack

## 30-second version

"I built the monthly commercial performance pack a UK and Ireland team would use: sales against budget and
last year for three brands and eleven territories, in two currencies. The key part is a bridge that splits
the gap to budget into volume, mix, price and FX, so a brand lead can see why they're ahead or behind, not
just by how much. I also did the BA work around it: stakeholder interviews, RACI, user stories, and a process
map that takes the pack from two days of copy-and-paste to about an hour."

## STAR

- **Situation:** The pack was manual, late (working day 3-4) and error-prone, and the one "vs budget" number
  triggered the same "why?" emails every month.
- **Task:** Define what each stakeholder needs, then automate the pack so it is on time, traceable and
  explains itself.
- **Action:** Wrote requirements with stakeholders (director, brand leads, finance, sales ops); agreed the FX
  rule with finance (constant currency, FX shown separately); built data checks with an issues log; built the
  volume/mix/price/FX bridge; produced an Excel pack where every total is a formula over a data sheet; and
  wrote tests, including one that recalculates the Excel formulas.
- **Result:** The pack shows that the company is 1.7% ahead of budget, but that this hides three stories: Brand
  N's volume beat, Brand I's late start in Scotland, and Brand B's adverse pack mix. The estimated time saving
  is about 156 hours a year.

## Questions you may be asked

**What is a price-volume-mix analysis?** It breaks the difference between actual and budget sales into
volume (selling more or fewer units), mix (selling a different combination of products or packs) and price
(selling at a different price). The three add up exactly to the total difference. I added FX because Ireland
sells in euros.

**Why separate FX?** If the euro strengthens, Ireland's sales look better in pounds without anyone selling
more. Finance and the business want to judge performance in constant currency, so I convert at the budget
rate to measure volume, mix and price, and show the currency effect on its own line.

**Brand B sold almost its budgeted volume but missed budget by 10%. How?** Mix. More patients are on the
smaller, cheaper pack than budgeted, so revenue per patient is lower even with the same number of packs.
That needs a different response from a volume shortfall: perhaps a pricing or pack strategy review.

**How did you handle bad data?** Checks on every run: wrong-case territory codes are fixed, unknown codes are
excluded and sent back to sales ops, exact duplicates are removed, and returns (negative units) are kept
because they really reduce sales. Every fix is logged in the pack so finance can see what changed.

**Why formulas in Excel instead of values?** Trust. A reviewer can click any total and see it sums the data
sheet. I also test that the formulas give the same numbers as the Python analysis.

**How would you roll this out?** Run it in parallel with the manual pack for two months, reconcile the two,
get finance sign-off, then switch over and retire the manual process.

## Skills this shows (match to the job description)

- Preparing reports: a stakeholder-ready monthly pack with KPIs, RAG and commentary.
- Gathering insights for stakeholders: requirements, RACI, user stories, process maps.
- Data interpretation: variance analysis, constant currency, data quality.
- Tools: Python (pandas), Excel (SUMIFS, conditional formatting), testing.

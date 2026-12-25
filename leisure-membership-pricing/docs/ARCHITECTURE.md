# Architecture

```mermaid
flowchart TB
    gen[datagen.py<br/>seeded CRM spells, price list,<br/>turnstile swipes] --> clean[cleaning.py<br/>rules + log]
    clean --> panel[panel.py<br/>members, joiners, leavers,<br/>tier changes by month]
    panel --> pilot[pilot.py<br/>difference in differences,<br/>bootstrap, placebo]
    gen --> cap[capacity.py<br/>visit rates, utilisation]
    panel --> base[scenarios.py<br/>baseline from last 12 months]
    pilot --> el[elasticities]
    base & el & cap --> proj[12-month projection<br/>for each option]
    proj --> appr[criteria, recommendation,<br/>tornado, break-even]
    appr --> out[report.py + charts.py<br/>RECOMMENDATIONS.md, 5 charts]
    truth[(planted truth<br/>in config.py)] -. tests only .-> pilot
```

`pipeline.run` does everything once and returns a `Results` object. The report and the CLI only
format it, so a number in the document can't drift from the model.

## Decisions

### 1. Spells, not member snapshots

The CRM exports one row per member per tier. Tier changes close one spell and open another, which
is how a real CRM records it. The monthly panel is built from spells with a difference array: +1 in
the start month, −1 after the end month. That makes it one pass per centre and tier.

### 2. Difference in differences, not before and after

A budget gym opened two months after the pilot started and raised churn everywhere. A before and
after at the pilot centres attributes that to the price (+25%). The comparison with centres that
kept £36 removes it (+14%). The estimate is a ratio of ratios, because churn is a rate and the
budget gym multiplied it.

*Rejected:* a regression with centre and month fixed effects. It answers a slightly different question (an additive change in churn) and,
with six centres, its clustered standard errors are unreliable. A parametric bootstrap of the four
group totals is simpler to explain to a Finance Director, and it is honest about count noise.

### 3. A placebo test is part of the method

The same estimator is run on a fake start date in the pre-period. If it found an "effect", the two
groups of centres weren't comparable and the pilot result couldn't be trusted. The test is in
`tests/test_pilot.py`.

### 4. Elasticities as the bridge between the pilot and the options

The pilot is one price change at one tier. Options change several tiers by different amounts. Turning
the pilot into churn, joiner and trade-down responses per 1% of price lets every option be costed
the same way. The weakest link, applying Standard's response to other tiers, is in the tornado.

### 5. Each centre projects from its own recent history

The baseline is each centre and tier's own last 12 months. That includes the budget gym's effect
and, at the pilot centres, the pilot price. So "hold prices" really means today's conditions
continuing. Price changes are measured against today's price at that centre, which is why rolling
£39 out (B) only changes three centres.

### 6. Crowding from the member mix

Visit rates per member are estimated by centre, tier and hour from the turnstile month. A projection
changes the member mix, and utilisation is recalculated from the new mix. Both sides count members the
same way: everyone live at any point in the month. Starting the projection from month-end members
instead would leave out a month of joiners and understate every projected peak. This is how a price
that moves people to Off-Peak relieves the evening peak, without a separate crowding model.

### 7. Criteria first, recommendation by rule

The three criteria are constants in `config.py`. `recommend` returns the option that passes all of
them with the most income, or `None`. The highest-income option (C) is not recommended because it
fails the crowding and concession tests. With today's data no option passes, so the report says that and
names the closest option (fewest misses, then most income) without recommending it.

## Testing

| Area | What is checked |
|---|---|
| Cleaning | Each rule on hand-built rows, including unreadable dates; the log adds up; no test accounts or duplicates survive |
| Panel | Counts on a three-member example by hand; members never negative; totals match the spells |
| Pilot | Estimators on hand-made group totals; the planted churn effect is inside the interval; placebo includes 1 |
| Capacity | Off-Peak has no peak visits; utilisation scales linearly with members |
| Scenarios | Hold equals baseline income; the prices of every option; criteria logic; members counted as in the panel; criteria re-tested at each end of every assumption; break-even really breaks even |
| End to end | The report handles both a pass and no pass; the committed README output and `RECOMMENDATIONS.md` match the model |

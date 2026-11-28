# Process: the monthly pack, before and after

## Current state (manual, about 2 working days)

```mermaid
flowchart LR
    A[Month-end close] --> B[Sales ops emails the CRM export]
    B --> C[Analyst pastes it into<br/>last month's workbook]
    C --> D[Fix territory codes<br/>by hand]
    D --> E[Look up euro rates,<br/>convert Ireland]
    E --> F[Refresh pivots,<br/>fix broken ranges]
    F --> G[Write commentary<br/>from scratch]
    G --> H{Finance check}
    H -- errors found --> C
    H -- ok --> I[Email pack, working day 3-4]
```

**Pain points** (from interviews with the analyst, finance and two regional managers):

1. Copy-and-paste into last month's file is where most errors start (a double-counted export last March).
2. Fixes to the export are not recorded, so finance cannot tell what changed.
3. FX is applied to the whole Ireland total, mixing a price cut and a currency move into one number.
4. The variance to budget is a single figure; brand leads ask "why" every month, and the analyst answers by
   email, separately for each brand.
5. The pack arrives on working day 3 or 4, too late for regional managers to act within the month.

## Future state (automated, about 1 hour)

```mermaid
flowchart LR
    A[Month-end close] --> B[Export lands in<br/>shared folder]
    B --> C[commercial-pack build]
    C --> D[Checks: case, unknown codes,<br/>duplicates, returns<br/>+ issues log]
    D --> E[Actual, budget, PY<br/>in GBP; FX split out]
    E --> F[Bridge: volume, mix,<br/>price, FX]
    F --> G[Workbook with formulas,<br/>charts, draft commentary]
    G --> H{Analyst + finance review}
    H --> I[Pack out on working day 2]
```

## Gap analysis

| Need | Current | Future | Closed by |
|---|---|---|---|
| On time | Working day 3-4 | Working day 2 | Automated build |
| Accuracy | 3 errors in 12 months | Checks run every time | Data checks + tests |
| Traceability | Pasted values | Formulas over a Data sheet; issues log | Workbook design |
| Explain the gap | One variance figure | Volume, mix, price, FX by brand and territory | Bridge |
| FX clarity | Mixed into Ireland total | Separate FX effect | Constant-currency method |

## Benefit estimate

| | Before | After |
|---|---|---|
| Analyst time per month | ~14 hours | ~1 hour of review |
| Time saved per year | | ~156 hours (about 4 weeks of work) |
| Brand "why" emails | ~3 per month | Answered by the bridge |

The time saved goes back into analysis the business asks for, such as the market and forecasting work in
the other two projects. These are planning estimates for a fictional team, not measured figures.

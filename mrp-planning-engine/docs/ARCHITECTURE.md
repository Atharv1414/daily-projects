# Architecture: MRP Planning Engine

## Overview

```mermaid
flowchart TB
    subgraph Inputs
        D[Demands<br/>sales orders + forecast]
        R[Scheduled receipts<br/>open POs and WOs]
        I[Item master<br/>stock, lead time, lot rule, safety stock]
        B[BOM lines<br/>qty per, scrap, effectivity]
        W[Work centres + routings]
    end
    subgraph Run["MrpEngine.Run (pure function of its inputs)"]
        G[BomGraph<br/>validate, cycles, low-level codes]
        L{{for each item in low-level-code order}}
        Q[Independent requirements<br/>forecast consumption]
        P[Dependent requirements<br/>from parents' planned releases]
        N[Netting loop per weekly bucket<br/>1. place open orders, 2. lot-size shortfall,<br/>3. offset by working-day lead time]
        PG[FIFO pegging]
    end
    D --> Q
    I --> N
    R --> N
    B --> G --> L
    L --> Q --> N
    L --> P --> N
    N --> PG
    N --> O[Planned orders + action messages]
    O --> C[RoughCutCapacity]
    W --> C
```

The run is a pure function, `PlanningInputs -> MrpResult`, in a project with no I/O and no package references. Persistence, API and CLI sit around it.

## The netting loop

For each item, in low-level-code order (every parent is planned before any of its components):

1. **Gross requirements.** Independent demand (customer orders, plus whatever is left of the forecast after orders consume it) is added to dependent demand. Dependent demand is each parent planned order's release quantity × quantity per ÷ (1 − scrap), placed in the parent's release week. BOM lines only apply if they are effective on the parent's release date.
2. **Walk the buckets** with a running balance that starts at on-hand minus allocated:
   - subtract the week's gross requirement;
   - while the balance is below safety stock, take the earliest open order not yet placed, as long as it is due no later than `RescheduleInWeeks` after this week. Place it here and record a message if this is not its due week (pull in, or push out beyond the damping);
   - if still short, the shortfall is the net requirement. The lot rule sizes the order, the receipt goes on the first working day of the week, and the release goes that many working days earlier. A release before the horizon start is flagged as past due and its dependent demand goes in week 0.
3. Open orders never placed are flagged to **cancel**.
4. **Pegging** matches requirements to supplies first-in, first-out, both in date order: stock first, then open orders in their planned week, then planned orders.

### Worked example (it is also a test)

Item A: 20 in stock, safety stock 5, lead time 5 working days, lot-for-lot. Open order WO-1 for 10 due in week 2.

| week | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|---:|
| gross | 10 | 15 | 20 | 0 | 25 | 10 |
| scheduled receipts (as placed) | | **10** | | | | |
| projected available | 10 | 5 | 5 | 5 | 5 | 5 |
| net requirement | | | 20 | | 25 | 10 |
| planned receipt | | | 20 | | 25 | 10 |
| planned release | | 20 | | 25 | 10 | |

Week 1 would drop to −5. WO-1 is due in week 2, inside the reschedule window, so it is pulled into week 1 ("expedite") instead of a new order being planned.

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Time model | Weekly buckets | Daily buckets, bucketless | Planners at this scale think in weeks, the grid fits a screen, and lead times are still offset exactly in working days and only then mapped to a bucket. The cost: two orders in one week are merged, and the exact day inside a week is lost. |
| Planning order | Low-level codes (longest path from an end item, by Kahn's algorithm) | Recursive explosion per end item | Each item is netted once with all its demand together, so shared parts such as bearings are sized for the total, not separately for each pump. |
| Open orders | Reschedule in within a window, otherwise plan new; push out with damping; cancel if never needed | Always reschedule; never reschedule | Pulling a casting in 20 weeks is fantasy, and planning new orders while ignoring open ones double-orders. The window and damping are planner settings, because the right values depend on the supplier. |
| Forecast | Greater of orders and forecast per bucket | Sum of both; orders only | The sum double-counts. Orders alone ignore known future demand. "Greater of" is the common ERP default; a consumption window across buckets would be a next step. |
| Lot sizing | Policy objects parsed from a string stored on the item, with min and multiple modifiers | Enum plus columns | New rules need no schema change, the string is readable in the database, and the format round-trips (tested). |
| Calendar | Bank holidays computed (Easter algorithm, substitute rules) plus configured shutdown days | Hard-coded dates | Works for any year; the shutdown is data. |
| Decimal maths | `decimal` everywhere, BOM extension rounded to 4 dp | `double` | Balances must add up exactly. Grossing up for 3% scrap (÷0.97) has no finite decimal form, so the rounding is explicit and documented. The invariant test caught this. |
| Net change | Trigger-maintained change log; replan changed items and their descendants; fall back to a full run if settings or the BOM/item fingerprint changed | Diffing inputs in the application; event sourcing | Triggers catch every write path, including ad hoc SQL. A clean item's parents are never dirty (otherwise it would be a descendant), so a reused plan is exactly what a full run would produce. A property test checks this with five random seeds. |
| Firming | `BEGIN IMMEDIATE`, latest-run check and a per-run firm version | Optimistic version column on each order | The plan as a whole goes stale, not single orders. Firming an order is consistent with the plan, so it moves the run's firm version forward and the next firm from the same plan still works. Any other change blocks firming until MRP runs again. |
| Results in memory | The latest run's full result is cached; orders and messages for every run are persisted | Persist the full grid and pegging | Grids and pegging for 96 items × 26 weeks are cheap to recompute and bulky to store. Older runs keep their orders and messages for comparison; grids for them return 404 (tested). |
| Persistence | Microsoft.Data.Sqlite with embedded, versioned SQL migrations | EF Core | The queries are simple and the triggers are the interesting part, so plain SQL keeps them visible. Decimals are stored as invariant text so they round-trip exactly. |

## Performance

See the benchmark in the README. A full run is O(items × weeks + BOM lines × planned orders) and handles 7,488 items in about 285 ms. Net change saves less than expected (about 2x) because fixed per-run costs dominate: building and validating the BOM graph, hashing the fingerprint, grouping demand and building the result. Next steps, in order of value:

1. Cache the `BomGraph` and fingerprint keyed on a BOM version number, rather than rebuilding them on every run.
2. Group demand and receipts only for dirty items.
3. Build result indexes (all orders, messages, the pegging dictionary) on demand.

## Known limitations

- Infinite-capacity planning: rough-cut capacity reports overloads but does not level them. Finite scheduling or capacity-constrained MRP would be the next layer.
- One site, no transfer orders between warehouses, no lot or serial tracking, no shelf life.
- Pegging is FIFO by date, not hard pegging to a customer order. That is fine for make-to-stock pumps; make-to-order booster sets might want hard pegs.
- Planned order ids include the bucket (`PL-ITEM-05`), so ids are stable across runs with the same inputs but not when an order moves week.
- The cached latest plan lives in one process. Several API instances would need a shared cache, or would have to recompute from the persisted run.
- The API keys in `appsettings.json` are demo values. In production they would come from a secret store, and the roles from an identity provider.

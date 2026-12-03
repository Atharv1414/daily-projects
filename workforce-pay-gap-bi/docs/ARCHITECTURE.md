# Architecture

## Data flow

```mermaid
flowchart TB
    subgraph raw[raw_* tables, loaded as delivered]
        RE[raw_events]
        RP[raw_payroll]
        RA[raw_applications / raw_requisitions]
        RO[raw_org_units / raw_grades / raw_employees]
    end
    RE --> SE[stg_events<br/>QUALIFY: drop re-sends,<br/>latest correction wins]
    SE --> DE[dim_employee SCD2]
    RO --> DO[dim_org<br/>recursive paths]
    RO --> DG[dim_grade]
    DM[dim_month]
    DE --> FH[fact_headcount_monthly<br/>periodic snapshot]
    DM --> FH
    DE --> FM[fact_movements<br/>transactions]
    SE --> FM
    RP --> FP[fact_pay<br/>ordinary pay, hourly rate]
    RA --> FR[fact_recruitment<br/>accumulating snapshot]
    DE --> GE[mart_gpg_employee]
    FP --> GE
    GE --> GQ[mart_gpg_quartiles]
    GE --> GS[mart_gpg_summary]
    FH --> AT[mart_attrition_monthly]
    FM --> AT
    FH --> HC[mart_headcount_current]
    FR --> RF[mart_recruitment_funnel]
```

## Model and grains

| Table | Grain | Notes |
|---|---|---|
| `dim_employee` | one row per employee per state change | SCD2: `valid_from`, `valid_to`, `is_current`; status active / on leave / left |
| `dim_org` | one row per unit | materialised `org_path` such as `/U000/U021/U022/` |
| `fact_headcount_monthly` | employee x month end | semi-additive: sum across people, never across months |
| `fact_movements` | one row per hire, leaver, promotion, transfer | joined to the SCD2 version valid that day |
| `fact_pay` | employee x pay period | ordinary pay and statutory hourly rate |
| `fact_recruitment` | one row per application | one date column per stage, furthest stage, days to accept |
| `mart_gpg_*` | report year (x quartile, x employee) | statutory figures, organisation-wide |

## Key decisions and trade-offs

### 1. Derive SCD2 from the event log, in SQL
Each HR event carries only what changed. The dimension is built with window functions: `last_value(col IGNORE NULLS)` carries each attribute forward, events on the same day collapse to the day's final state, and `lead(effective_date) - 1 day` closes each interval.
*Rejected:* maintaining the SCD2 incrementally with MERGE on each load. It is faster for very large histories, but replaying the full log is simple, idempotent, takes 16 ms here, and automatically absorbs back-dated corrections, which incremental SCD2 handles badly.

### 2. A fixed precedence for same-day events
The first version ordered events by `(effective_date, recorded_at)`. When a transfer and a termination were recorded at the same moment, the database was free to apply them in either order, and the headcount changed by one between builds. The reconciliation check caught it. Events now apply in a declared order (hire, changes, leave, termination) with `event_id` as the final tie-breaker, and the movement fact is built from the event log itself so both movements are counted.

### 3. The statutory pay gap, and the judgement calls
- **Population:** employed on 5 April (including people on leave) = relevant employees; of those, anyone on reduced pay for leave in the April period is excluded from hourly figures ("full-pay relevant"), but still counts for bonus figures.
- **Ordinary pay:** basic plus allowances and shift premium; overtime and bonus excluded.
- **Hourly rate:** the regulations' method for a monthly period, weekly pay = pay x 7 / days in period, divided by weekly hours. For joiners and leavers the days they were employed are used, because their pay is pro-rated; without this a new starter appeared to earn £4.98 an hour.
- **Quartiles:** ordered by hourly rate to the penny and cut with `NTILE(4)`. Where equal rates straddle a boundary, men and women alternate inside the tie so it is split evenly, as the guidance asks. Rates are rounded half-up identically in SQL and pandas (`floor(x * 100 + 0.5)`) after the reconciliation showed Python's half-even rounding moving one person across a boundary.
- **Gender:** the regulations use the binary categories recorded by the employer; employees without one are counted and reported, not guessed.

### 4. An independent implementation as the test oracle
`gpg.py` recomputes every figure from the raw extracts with pandas, sharing no code with the SQL. The two agree on all five years (population counts exactly, percentages within the last rounding digit). This is the strongest evidence the published numbers are right, and it turned up two real bugs during development (above).

### 5. A semantic layer instead of SQL in the dashboard
Each metric has one definition, a source fact, allowed dimensions and a sensitivity flag. The query builder refuses to combine metrics from different facts (which would need a drill-across the layer does not attempt), refuses unknown dimensions, binds every filter value as a parameter, and treats snapshot facts as semi-additive: without a month grouping or date range, headcount means the latest month end rather than a sum of months.
*Trade-off:* it is deliberately small. A production team would use dbt's semantic layer or a BI tool's model; this shows the same ideas in about 200 lines that can be read in one sitting.

### 6. Row-level security by organisation subtree
A user's scope is a set of units; each grants its subtree through a prefix match on the materialised path. Access follows the organisation: if a team moves, its people move with it. Pay is protected separately (a permission, not a scope), and the statutory pay gap is organisation-wide by law, so it is shown whole to those allowed to see pay and not at all to others.
*Rejected:* a bridge table of every ancestor-descendant pair. It is the right tool for ragged hierarchies with many levels and frequent queries by ancestor; with five levels, paths are simpler and easier to audit.

### 7. Static HTML dashboards per user
The dashboard is rendered per user into `reports/dashboard/<user>/` with Plotly (the library from a CDN), so the security boundary is the build, not client-side filtering: a manager's pages simply do not contain other sites' data.
*Trade-off:* no live filtering beyond what Plotly menus offer. A Streamlit or BI-tool front end would add that at the cost of a server.

## Known limitations

- Pay periods are monthly only; weekly-paid staff would need the weekly formula and their own pay calendar.
- Salary sacrifice, which reduces ordinary pay under the regulations, is not modelled.
- Rehires get a new employee id, so continuous service across a gap is not tracked.
- Bonus pay is attributed to the month paid, not pro-rated for part-time hours (the regulations do not pro-rate bonus either, which is one reason bonus gaps are large).

## Next steps

1. Equal-pay analysis within grade (a regression of hourly pay on grade, tenure and hours), to separate "same job" from "different jobs".
2. Incremental loads: an append-only raw layer with watermarks, and the SCD2 rebuilt only for employees with new events.
3. A narrative generator that drafts the published pay gap statement from the marts for HR to edit.

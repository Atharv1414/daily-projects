# Architecture

## The question

Under IFRS 9 a bank sets money aside for loans that have not gone wrong yet. The amount (the *loss allowance*) rests on models, forecasts and judgement, and every month someone asks why it changed. This project answers that from account level upwards, with each figure defined once and checked against something independent.

## Flow

```mermaid
flowchart TD
    subgraph raw [Extracts: 871,000 ledger rows and reference data]
      L[Month-end ledger<br/>re-sent files, corrections, blanks] 
      A[Account master]
      P[Model parameters<br/>v1, v2]
      S[Economic scenarios<br/>four per quarter]
      G[General ledger]
    end
    L --> ST[01 staging<br/>latest load wins, quarantine]
    A --> D[02 dimensions<br/>validity intervals]
    P --> D
    S --> D
    ST --> F[04 fct_account_month<br/>stage, PD, allowance]
    D --> F
    M[03 macros<br/>stage_of, ecl] --> F
    M --> V[05 fct_ecl_movement<br/>nine drivers per account]
    F --> V
    F --> R[06 marts<br/>position, movement, migration,<br/>vintage, calibration, GL]
    V --> R
    G --> R
    R --> Q[Semantic layer<br/>metrics + row-level security]
    R --> H[One HTML file per user]
    R --> C[12 controls]
    N[NumPy reference] --> C
```

## The model in five lines

- **Stage 1**, performing: losses expected from defaults in the next year.
- **Stage 2**, risk has risen significantly: losses over the whole remaining life. Triggered by 30 days past due, or a PD at least 2.5 times that at origination and one percentage point higher.
- **Stage 3**, in default: 90 days past due, or within three month ends of it (probation).
- Allowance = chance of default × loss if it happens × amount owed, discounted, for each of four economic scenarios, then weighted.
- Overlays add a percentage where management knows the model is wrong.

## Decisions and trade-offs

### The formula is a SQL macro
The monthly snapshot needs the calculation once per account. The movement analysis needs it four more times, with a mixture of old and new inputs. Copying a formula five times is how waterfalls stop adding up, so `ecl()` and `stage_of()` are DuckDB macros and everything calls them. Macros are specific to the database; on SQL Server this would be an inline table-valued function.

### Scenarios are packed into a list
A scenario set is one row holding a list of four structs. The macro loops over the list, so a set is one join and one argument. Four rows per set would multiply an 860,000-row fact by four before every aggregation. The cost is that a scenario's own loss is not stored; it can be recomputed when needed.

### Attribution by switching inputs one at a time
For each account present in both months the inputs change in a fixed order: exposure, stage, grade, model, scenarios, overlay. Each driver is the difference that step made, so the steps always add up, with no "other" column.

The order matters for how much each driver gets, because the effects multiply. Averaging over all orders (Shapley values) would remove that, for 64 calculations per account instead of four, and nobody could check one by hand. The fixed order follows the one banks commonly use in their disclosures.

**A mistake worth recording.** The first version gave every stage change to "stage transfers". A test that a new model version on its own moves nobody to stage 2 failed: higher PDs push accounts over the one-point threshold even though the customers are unchanged (340 accounts in October 2025). The stage step now uses the stage the account *would have had on the old model*, and the rest belongs to the model.

### Origination risk is restated with today's model
The stage 2 test compares PD now with PD at origination. Comparing a v2 PD with a v1 PD would move thousands of unchanged customers. Origination grades are looked up in the model in force today, which leaves only the threshold effect described above.

### Semi-additive balances
Loans add up over brands and products but not over months. Each component of a metric is marked as a month-end value or a flow, and the query builder picks the last month or adds up accordingly. Metrics that need both (cost of risk) aggregate each mart separately and join the results, so no join can multiply rows.

### Security in the file, not in the page
Each user's dashboard contains only the rows they may see. Hiding rows with JavaScript would send them to the browser anyway. Filters are combined with the user's rule and can only narrow it.

### The dashboard's arithmetic is tested
The page recalculates everything when a filter changes, so the definitions exist a second time in JavaScript. They live in one file without any display code, and the tests run it in Node on the page's own data and compare ten figures with the semantic layer for five combinations of user and filter and two periods.

### An independent calculation
`reference.py` recomputes stage and allowance in NumPy from the raw extracts and shares no code with the SQL. It agrees on 120,086 account-months to a fraction of a penny. It has the same author, so it protects against slips and not against a shared misunderstanding of the standard.

## Vintages and calibration

- **Vintage curves** use only loans made inside the window. For older loans the early defaults happened before the data starts, which would make them look safer than they were. A cohort's curve stops at the age of its youngest loan.
- **Calibration** follows non-defaulted accounts for twelve months. The prediction is compared with a 95% Wilson interval around the actual rate. Accounts in one portfolio share an economy, so real uncertainty is wider than the interval, and "too low" should start a conversation, not end one.

## Known limitations

- Synthetic data. The weakness of model v1, the 2026 squeeze and Tidewell's looser lending were put there to be found.
- Constant yearly default hazard, one loss rate per product, no collateral values, no recoveries after write-off, and interest on stage 3 loans is not suspended.
- Loans bought already impaired and modified loans are outside the model.
- The warehouse is rebuilt in full in under two seconds. At a real bank's volume the snapshot and movement would be loaded one month at a time.

## Next steps

1. Incremental monthly load with a locked, published version of each month.
2. Sensitivity: the allowance at 100% weight on each scenario, which banks must disclose.
3. A challenger model scored side by side before it is approved.

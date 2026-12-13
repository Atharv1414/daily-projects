# Architecture: Fellmoor Mutual claims reserving

## Layers

```mermaid
flowchart TD
    subgraph generated[generated: simulated universe, built in SQL]
        IDX[gen_claims_index<br/>monthly inflation]
        RC[raw_claims<br/>re-sends, messy codes, storm]
        RT[raw_claim_transactions<br/>payments, case moves, recoveries,<br/>reversals, duplicate rows]
        RP[raw_earned_premium]
    end
    subgraph staging
        SC[stg_claims] --> ST[stg_claim_transactions]
        SP[stg_earned_premium]
    end
    subgraph intermediate[intermediate: as-at triangles and factors]
        V[int_valuations<br/>current + prior] --> TC
        M[int_claim_movements] --> TC[int_triangle_cells]
        TC --> TL[int_triangle_long] --> LR[int_link_ratios] --> DF[int_development_factors]
        DF --> TF[int_tail_factors] --> CF[int_cumulative_factors]
        CF --> PS[int_projected_square<br/>recursive CTE]
        DF --> MP[int_mack_parameters]
    end
    subgraph marts
        CL[fct_chain_ladder] --> BF[fct_bornhuetter_ferguson<br/>+ Benktander, Cape Cod]
        PS --> MO[fct_mack_origin] --> ML[fct_mack_line]
        BF --> SEL[fct_reserve_selection] --> SUM[rpt_reserve_summary]
        ML --> SUM
        PS --> AVE[fct_actual_vs_expected]
        SEL --> HS[fct_hindsight]
        RD[rpt_reporting_delay]
    end
    RC --> SC
    RT --> ST
    RP --> SP
    ST --> M
    SC --> M
    CF --> CL
    MP --> MO
```

## Key decisions and trade-offs

| Decision | Chosen | Rejected, and why |
|---|---|---|
| Triangle source | Built from transactions, as at a valuation date | Snapshotted triangles from a finance system: cannot be re-cut by line, date or definition, and hide the duplicates and reversals that staging has to handle |
| Several valuations | A `valuation` dimension (current, prior) through every intermediate model | Running dbt twice with different vars: actual-vs-expected needs both in one warehouse |
| Shape | Long format (one row per cell and measure) | Wide pivoted triangles: every factor and projection would be written per column; the pivot is an analysis instead |
| Factor selection | Volume-weighted over the latest 8 diagonals, incurred floored at 1.0 from age 8 | All-origin weighting (slow to react to the 2022-23 inflation); simple average (lets small origins swing the factor); hand selection (not reproducible) |
| Tail | Exponential decay fit with `regr_slope` on ln(f - 1), extended 40 quarters | Inverse power (fatter, more arbitrary for this data); no tail (bodily injury would lose about 1% of ultimate) |
| Products of factors | `exp(sum(ln f))` reverse window, cross-checked by a recursive-CTE test | Recursive product in the model (slower to read and to run) |
| Completing the square | Recursive CTE rolling each origin forward | Closed form with CDFs: fine for ultimates, but Mack and actual-vs-expected need every intermediate cell |
| Uncertainty | Mack with the full covariance term, CV applied to the selected reserve | Bootstrap ODP (needs many simulations; better done in Python than SQL); ignoring covariance (understates bodily injury SE by 11%) |
| Immature origins | Bornhuetter-Ferguson below 60% developed | Chain ladder everywhere: a CDF of 45 on bodily injury paid at age 1 makes the estimate hostage to a few early payments |
| Testing truth | The simulator keeps the future, so `fct_hindsight` scores every method | Only actual-vs-expected: real teams have nothing better, but simulation lets us show which method was right |

## What the hindsight says (and what was not done about it)

On the three bodily-injury origins below the BF threshold, plain BF overstates the truth by 18.5%: the plan loss ratio of 70% is stale, because recent bodily-injury quarters are running at 53% to 56%. Cape Cod, which estimates the loss ratio from the data, halves that error to 9.1%; incurred chain ladder is 8.2% out with almost no bias. The selection rule was **not** changed to whichever method the hindsight preferred, because that would tune the method on data a real reserving team never has. The recommendation is to refresh the BF prior (or adopt Cape Cod) and to keep reviewing the threshold with actual-vs-expected.

## Limitations and next steps

- Quarterly granularity only; a monthly triangle would show the storm and inflation shocks more sharply.
- The claims-inflation index is illustrative and applied uniformly to all lines. A Berquist-Sherman style adjustment for the calendar-year effect, or separating inflation before projecting, would be the next methodological step.
- Mack excludes the tail and assumes the chain-ladder model holds; a bootstrap would give a full distribution (the lognormal 75th percentile is an approximation).
- Catastrophe claims (the January 2024 storm) are flagged but not removed from the factors; most teams would project them separately.
- Reinsurance, expenses (ULAE) and discounting are out of scope.

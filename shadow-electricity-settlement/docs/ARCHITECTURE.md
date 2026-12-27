# Architecture

## Layers

```mermaid
flowchart TB
    subgraph raw[raw: generated]
        SIM[sim_*<br/>the truth and the planted mistakes]
        FEED[raw_*<br/>what a supplier would receive]
        SIM --> FEED
    end
    subgraph staging
        CH[stg_read_checks] --> RF[stg_read_files]
        CH --> RD[stg_readings]
        ES[stg_estimates]
    end
    subgraph intermediate
        CAL[int_working_days<br/>int_run_calendar]
        LF[int_loss_factors] --> RT[int_rates]
        IN[int_shadow_inputs<br/>incremental]
        DD[int_detail_differences] --> DP[int_difference_periods]
    end
    subgraph marts
        FS[fct_settlement]
        FD[fct_difference]
        UN[mart_unexplained]
        CL[mart_claims]
    end
    FEED --> CH & ES & LF & DD
    CAL --> LF & IN
    RF --> IN --> DD
    IN & RT & RD & ES --> FS
    RT & RD & ES --> DP --> FD
    FS & FD --> UN
    FD --> CL
```

`sim_*` tables hold what really happened. Apart from the plain half-hour calendar, `sim_periods`, only the generator and the tests read them. The staging, intermediate and mart models see only what a supplier would see.

The generated agent needs run dates and cut-offs too, so `raw_settlement_detail` and `raw_settlement_statement` read `int_run_calendar`. The dates are public facts. Its volume calculation is written separately from ours, on purpose: two copies of one mistake would reconcile perfectly.

## Decisions

### Split the difference at meter level, prove it at bill level

The bill gives one volume per region and half-hour. The detail report says which meters, loss classes and read files were used. Causes can only be seen in the detail, but money is only owed on the bill. So:

1. `fct_difference` finds and values causes from the detail.
2. `fct_settlement` compares the bill with our own volume, without looking at causes.
3. `mart_unexplained` subtracts one from the other. A test fails if more than a penny is left on any day and run.

### Order of the split

With energy *k*, loss factor *f* (including the regional correction) and price *p*, the difference is `k₂f₂p − k₁f₁p`. When both *k* and *f* are wrong, there is no single right way to share it. The order here is:

1. Should the meter be on the bill at all? If not, everything goes to that cause.
2. Wrong energy, at **our** loss factor: `(k₂ − k₁) f₁ p`
3. Wrong loss factor, on the energy **charged**: `k₂ (f₂ − f₁) p`

The steps add up exactly. The cost is that a wrong read on a meter with a wrong loss class puts a little more on the loss class. A symmetric split (Shapley) would treat them alike, but nobody could check it by hand, and a claim has to be checked by the other side.

### Which cause is it?

| Ours | Theirs | Cause |
|---|---|---|
| not our customer | charged | customer had left |
| our customer | not charged | customer missing |
| any | a file we refused | impossible read used |
| a file | an estimate | estimate used although a read was sent |
| newer version | older version | old version of a read used |
| same file, or both estimates | same | no energy difference |

The last row was a bug once. Two estimates with a different loss class were also reported as "estimate used", with £0. The test that looks for invented mistakes caught it, and a unit test now covers it.

### A run may only use what was known

Reads count from the day they first arrived, and only up to two working days before the run. The same goes for loss factors, which have two dates: *valid from* and *published on*. The factors for 1 October were corrected on 5 December, so R1 for some days uses the old number and for others the new one, and both are right. Without the second date, every early run would show a false difference.

### An incremental model that never looks back

Everything a run uses is fixed by its cut-off. `int_shadow_inputs` therefore adds new runs and never touches old ones; there is no look-back window. `scripts/check_incremental.sh` builds in four steps and compares with a rebuild.

This holds because the inputs are append-only. If the customer book were corrected backwards, old runs would have to be rebuilt.

### Read files as lists

A file is stored as one row with a list of 48 (or 46, or 50) values, as it arrives. Checks work on the list. It becomes one row per half-hour only in `stg_readings`. That model keeps refused files, because the agent may have used one and we need to value it.

### Days without special cases

Half-hours are generated in UTC and numbered by UK date, so the day the clocks go back gets 50 by itself. Loss bands use UK clock time.

## Simplifications

* Run timings follow the classic GB timetable. The move to market-wide half-hourly settlement shortens it; the timetable is a seed file.
* Targets for real reads are this project's own.
* One price for being short and long, the same in every run. In reality it can be revised.
* Three regions and three loss classes instead of 14 and many.
* Every meter sends half-hourly reads. There are no quarterly meters.
* The regional correction factors are taken as given. A supplier cannot check them alone.
* The final run is treated as the end of the normal process. A formal dispute can reopen a day, under rules that are not modelled.

## Limits and next steps

* The rule for impossible reads is simple: a hundred times the usual use. It finds wrong units. Files that are 50% too high pass, and are replaced only when a corrected file comes.
* Volume: the default 800 meters give 2.2 million half-hours and build in about 8 seconds. A trial with 5,000 meters ran out of disk on a laptop with 6 GB free, because three models join runs, meters and half-hours in one step. `profiles.yml` now caps scratch space at 2 GB so that a large build fails early. The next step would be to aggregate each file to daily money per run before joining, or to build one week at a time.
* A provision for days that are not yet final would be useful to finance.

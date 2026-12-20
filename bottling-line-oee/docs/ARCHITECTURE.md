# Architecture

```mermaid
flowchart LR
    subgraph raw[raw: generated in SQL]
        S[sim_minutes<br/>the truth] --> E[raw_machine_events]
        S --> C[raw_counter_readings]
        S --> F[raw_fill_checks]
        R[raw_rota] --> S
        O[raw_orders] --> S
        SEED[seeds: lines, products,<br/>reasons, ideal rates]
    end
    subgraph stg[staging]
        E --> SE[stg_machine_events]
        C --> SC[stg_counter_readings]
        R --> SS[stg_shifts]
        O --> SO[stg_orders]
        F --> SF[stg_fill_checks]
    end
    subgraph int[intermediate]
        SE & SS --> IV[int_state_intervals]
        SC --> MO[int_minute_output<br/>incremental]
        SS & SO --> SH[int_shift_orders]
        SEED --> DR[dim_ideal_rate<br/>SCD2] --> SH
        IV & MO & SH --> RM[int_running_minutes]
    end
    subgraph marts[marts]
        IV & RM & SH --> FO[fct_shift_oee]
        FO --> FL[fct_oee_loss]
        IV --> FS[fct_stop]
        FO --> SUM[mart_oee_summary] & STD[mart_standard_change] & SPD[mart_speed_trend]
        FL --> LT[mart_loss_tree]
        FS --> PAR[mart_downtime_pareto] & REL[mart_reliability] & CM[mart_changeover_matrix]
        CM --> CS[mart_changeover_sequence]
        SF --> FC[mart_fill_control] --> FE[mart_fill_episodes]
    end
    marts --> D[docs/dashboard.html]
```

## Two machines that disagree

A line has two sources of information. The **terminal** logs stops with a reason, but ignores any stop under three minutes. The **counter** says what was made each minute and nothing about why. Neither gives OEE alone:

| Loss | Comes from |
|---|---|
| Breakdowns, changeovers, waiting, logged short stops, not coded | terminal |
| Micro-stops | the terminal says running, the counter says less than half of ideal output |
| Slow running | what is left of running time after output and micro-stops |
| Rejects | reject counter; "start-up" if within 20 minutes of a changeover |

Slow running is a remainder on purpose. It means the nine losses and the good time always add up to planned time, and one test checks that for each of the 1,404 shifts. The price is that a measuring error ends up in slow running.

## Decisions and trade-offs

**Store seconds, not percentages.** Every fact column is in seconds at the ideal rate, so any slice can be added up and divided at the end. Macros in `macros/oee.sql` hold the four formulas. Storing OEE per shift would be simpler to read and wrong as soon as somebody averages it.

**The ideal rate is a type 2 dimension.** A shift is judged by the rate valid on its day, so history does not change when a rate does. That is the correct record and also how a lowered target becomes an "improvement". `fct_shift_oee` carries the original rate as well, and `mart_standard_change` shows the two effects apart.

**Wrapped or restarted?** When a 16-bit counter goes down, either it passed 65,535 or the PLC restarted. The model adds the modulus back and asks whether the line could have made that many units in the time. If not, it was a restart. A fixed rule such as "the old value was above 49,000" is simpler, but invents up to 16,000 units when a restart comes at the wrong moment.

**Shifts in UK time, everything else in UTC.** The night shift of 24 October is nine hours long. Planned time taken as "eight hours per shift" would give that night more than its true OEE. A unit test fixes the three shifts around the change.

**Intervals are clipped to the shift.** One range join splits stops at a handover, ends stops whose OFF message was lost, and removes time between shifts. `fct_stop` joins the split ones up again, because MTBF counts breakdowns and not rows.

**One incremental model, the one with volume.** `int_minute_output` (about 670,000 rows) reprocesses two days on each run, because some readings arrive 26 hours late, and reads one day more so that the first recalculated row has a reading before it. Readings more than two days late would be missed; a weekly full refresh is the usual answer. Everything else is rebuilt, which takes about a second. `scripts/check_incremental.sh` loads day by day and compares the result with a rebuild.

**After changing the source or a formula, run `--full-refresh`.** Without it an incremental table keeps old rows. `assert_output_matches_the_truth` fails when that happens.

**Frozen control limits.** The fill chart takes its limits from each line's first four weeks and keeps them. Limits that are recalculated all the time follow a drift and stop reporting it.

**Four rules mean more false alarms.** With all four Western Electric rules, 1% to 2% of checks on steady lines give a signal. Joining signals into episodes keeps the list short; using rule 1 alone would be quieter and would find a small drift later.

**Brute force for the changeover sequence.** A recursive query tries all round trips through the formats. With four formats that is six. The number grows as (n - 1)!, so past about ten formats it needs another method.

**DuckDB and a static page.** No server, and a reviewer can open the dashboard from a clone. The page repeats the division in JavaScript, which is a second place for the formula to go wrong, so the export script compares its total with the mart and stops if they differ.

## What the tests prove

* Output derived from the damaged counters is within 0.1% of the generator's truth for every line (it is exact in the default build).
* At least 80% of unlogged micro-stop time is found, and no more than 110%.
* The planted fill drift on line 1 is the longest episode in the plant.
* Losses explain planned time, OEE equals availability x performance x quality, and all levels add up to the site.

## Limits

* One product per shift: orders only start at the start of a shift.
* Lost contribution assumes that extra output could be sold. That is true of a line that is a bottleneck and false of the others.
* Comparing four weeks before with four weeks after has no control group. The 2.4 points of "real change" on line 3 are within normal variation: the generator planted none.
* Micro-stops near the edge of a minute look like slow running. About 10% of their time is put down to the wrong loss.

# Architecture

## Context

The (fictional) Calder Vale League's analytics team receives an event feed for every match:
passes, carries, shots, tackles, interceptions and fouls with pitch coordinates and player ids.
Club performance staff ask the same questions every week: who is getting lucky, which chances
are we creating, does the table lie, did the new manager really change anything, and which
players stand out per 90 minutes. This project answers them in SQL, as a dbt project on DuckDB,
with every business rule tested.

## Data flow

```mermaid
flowchart LR
    subgraph raw["raw (generated in SQL)"]
        SEED[(seeds: clubs,<br/>manager appointments)]
        FX[raw_fixtures<br/>circle-method schedule]
        PL[raw_players]
        LU[raw_lineups]
        GP[gen_possessions<br/>simulation internals]
        EV[raw_match_events<br/>dupes, v2 corrections,<br/>missing x/y]
    end
    subgraph staging
        SE[stg_match_events<br/>QUALIFY latest version]
        SF[stg_fixtures] & SL[stg_lineups] & SP[stg_players] & SM[stg_manager_appointments]
    end
    subgraph intermediate
        SH[int_shots<br/>xG macro]
        PC[int_possession_chains<br/>gaps-and-islands]
        TS[int_team_match_stats<br/>PPDA, field tilt]
        GD[int_goal_distributions<br/>recursive Poisson-binomial]
        ELO[int_elo_ratings<br/>recursive CTE] --> EH[int_elo_history]
    end
    subgraph marts
        F1[fct_match_events<br/>incremental]
        F2[fct_team_matches<br/>expected points]
        LT[mart_league_table] & TR[mart_table_by_round] & FL[mart_finishing_luck]
        EF[mart_elo_forecast<br/>ASOF join] & MC[mart_manager_change<br/>SCD2 range join]
        HA[mart_home_advantage<br/>CUBE] & RD[mart_rest_days] & PS[mart_player_season]
    end
    SEED --> FX --> LU --> EV
    SEED --> GP --> EV
    FX --> SF
    EV --> SE --> SH & PC & TS & F1
    SH --> GD --> F2
    TS --> F2 --> LT & TR & FL & HA & RD & MC
    TS --> ELO
    EH --> EF
    SM --> DM[dim_manager SCD2] --> MC
```

## Layers

| Layer | Materialisation | Purpose |
|---|---|---|
| `generated` (schema `raw`) | table | Deterministic synthetic league built with `range()` and `hash()`; `gen_possessions` holds the simulation's hidden state and is read only by the event-feed generator. |
| `staging` | view | Type-casting, de-duplication (`QUALIFY row_number()`), flags. One model per source. |
| `intermediate` | table | Reusable building blocks: shots with xG, possession chains, team-match stats, goal distributions, Elo. |
| `marts` | table (one incremental) | Facts, dimensions and question-shaped marts consumed by the weekly pack (declared as an exposure). |

## Key decisions and trade-offs

**1. Generate the data in SQL, inside the project.** `dbt build` alone recreates every row
(about 200,000 events) in roughly two seconds, CI needs no download, and the data is identical on
every machine because `hash()` replaces a random seed. *Rejected:* committing CSV seeds (a few
MB, and unreadable diffs) and a Python generator (a second language to maintain for a SQL
project). *Cost:* the generator SQL is long and has to be kept separate from analysis models;
the `gen_possessions` table is documented as off-limits to analysis.

**2. The xG model is a macro, not a fitted model.** A logistic function of distance, angle,
header and pressure (`macros/football.sql`) keeps the model inspectable and testable in SQL.
*Coefficients:* intercept -0.55, distance -0.12 per metre, angle +1.20 per radian, header -0.90,
pressure -0.35; penalties fixed at 0.76. *Limitation:* the generator uses the same function
scaled by each club's hidden finishing skill, so in this synthetic world the model is correct by
construction. With real data it would be fitted (logistic regression) and calibrated on a
held-out season.

**3. Expected points from the full goal distribution, not from Poisson on total xG.** Folding
each shot in as a Bernoulli trial (a Poisson-binomial distribution) respects that ten 0.1 xG
shots are not the same as one 1.0 xG chance. It needs a recursive CTE that carries the whole
distribution as a DuckDB list. *Rejected:* a Poisson approximation (simpler, but overstates the
chance of high scores for teams with many low-quality shots) and Monte Carlo simulation in SQL
(slow and non-deterministic without care).

**4. Elo as a recursive CTE with list state.** Ratings must be updated strictly in kick-off
order because each match depends on the last. Carrying all 16 ratings as one list per step makes
that a single recursive CTE with 240 steps. *Trade-off:* list indexes require club ids 1..N
(guarded by a singular test); for thousands of clubs a procedural or Python step would scale
better.

**5. ASOF join for "rating before kick-off".** The Elo history is a time series; the forecast
mart looks up the latest rating strictly before each kick-off with an `ASOF JOIN`, the same
pattern used for prices or exchange rates. This guarantees no look-ahead leakage into the
forecast that is scored with the Brier score.

**6. Manager spells as a type 2 dimension.** `dim_manager` derives `valid_from`/`valid_to`
from the appointment log with `lead()`. Matches attach to the manager in charge with a range
join. *Rejected:* a dbt snapshot, which only records history from the day it starts running and
cannot reconstruct past spells.

**7. Incremental event fact with delete+insert.** New feed rows are selected by an
`ingested_at` watermark; corrections to events already loaded replace them through
`unique_key = event_id`. A singular test proves the fact equals the de-duplicated staging view.
*Rejected:* `append` (would keep both versions of corrected events) and `merge` (not needed for
a single-key replace on DuckDB).

**8. Coordinates are kept null when the feed omits them.** 976 events (0.5%) have no location.
Imputing them would invent field-tilt and PPDA evidence; they are flagged and excluded from
location-based measures instead.

## Testing

72 tests run with `dbt build`:

* **Generic tests** on keys, accepted values and relationships at every layer.
* **8 unit tests** (dbt 1.8+ `unit_tests`) on hand-written inputs: version/duplicate handling and
  minute formatting in staging, the gaps-and-islands chain logic, shot geometry, the recursive
  goal distribution (0.5 and 0.2 xG shots must give 0.4 / 0.5 / 0.1), points and PPDA, the SCD2
  validity ranges, streak detection and the table's tie-breakers. One of them caught a real bug:
  minutes were rendered as "2.0" because `floor()` returns a double.
* **13 singular tests** that reconcile numbers across models: scores equal goal events, league
  points equal 3 per decisive match plus 2 per draw, goal distributions sum to one, each match's
  expected points lie between 2 and 3, Elo is zero-sum, the running table's last round matches
  the final table, eleven players are on the pitch at every checkpoint, no club plays twice
  within two days, and the xG model ranks closer, unpressured, foot shots higher.

## Known limitations and next steps

* One synthetic season: the generator does not model fatigue or a manager effect, so the "no
  effect" findings in the README are what the analysis should recover, not evidence about real
  football.
* Shots are treated as independent within a match; rebounds are positively correlated in real
  data.
* The draw probability in the Elo forecast is the league's base rate; an ordered-logit model
  would make it depend on the rating gap.
* SQLFluff 3.5 cannot parse DuckDB 2.0's `lambda` syntax, so the two `list_transform` calls are
  wrapped in `noqa` ranges.

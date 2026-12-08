# Architecture

## Layers

```mermaid
flowchart TB
    subgraph seeds
        AP[airports] & AC[aircraft] & BM[aircraft_base_moves] & LF[lines_of_flying]
    end
    subgraph generated["generated (schema raw)"]
        CAL[gen_calendar] --> WX[raw_weather]
        CAL --> AV[gen_aircraft_availability]
        AV --> PL[gen_flight_plan]
        WX --> PL
        PL --> ACT[gen_flight_actuals<br/>recursive simulation]
        PL --> SCH[raw_flight_schedule] & BK[raw_bookings]
        ACT --> OO[raw_oooi_events] & DC[raw_delay_codes]
    end
    subgraph staging
        SCH --> S1[stg_flight_schedule]
        OO --> S2[stg_oooi_events]
        DC --> S3[stg_delay_codes]
        BK --> S4[stg_bookings]
        WX --> S5[stg_weather]
    end
    subgraph intermediate
        S2 --> I1[int_flight_times] --> IQ[int_oooi_quarantine]
        S1 & I1 & S4 --> I2[int_flights] --> I3[int_rotations]
        S3 --> I4[int_coded_delays]
        I3 & I4 --> I5[int_delay_attribution]
        I3 --> I6[int_delay_chains]
        I2 & S5 --> I7[int_weather_at_departure]
    end
    subgraph marts
        I2 & I3 & I4 & I5 & I7 --> F[fct_flights]
        F --> M[12 analysis marts]
        DA[dim_aircraft SCD2] --> F
    end
```

The generator models are the only ones allowed to read `gen_*` truth tables. Everything from staging onwards works only from what a real airline would have: the schedule export, ACARS messages, delay codes, bookings and weather. Singular tests then compare the analysis with the truth.

## Key decisions and trade-offs

### Generate the data in SQL
The data is created by dbt models with deterministic hash-based random draws (`unit_random`, `exp_random`, `normal_random` macros), so `dbt build` is the only command needed, the same data appears on every machine and in CI, and a `days` var scales the volume. *Rejected:* a Python generator writing CSV or Parquet files (another runtime, files to commit or regenerate) and dbt seeds for large tables (slow, and committed data over 1 MB). *Trade-off:* `hash()` output is stable for a DuckDB version, not across major versions, so numbers may shift slightly if DuckDB is upgraded; the requirements file pins it.

### Simulate the operation with a recursive CTE
An aircraft's next departure depends on when it actually arrived, which depends on its previous departure. A recursive CTE walks each line of flying sector by sector: `out = max(scheduled out, previous in + minimum turn) + new delay`. Cancelled out-and-back pairs carry the aircraft's availability forward. *Trade-off:* the recursion is per aircraft-day, so there is no swapping of aircraft between lines to recover a bad day (real operations controllers do this).

### Decompose delay from ACARS times, not delay codes
Knock-on delay is computed from times: `min(departure delay, max(0, inbound in + minimum turn - scheduled out))`. Codes are used only to name the cause of the new delay. This is how the industry's reactionary-delay statistics are produced, and it is robust to coding errors; the project then audits the codes against it. *Trade-off:* the minimum turn is a fixed number per aircraft type; in reality it varies with the stand, the handler and whether passengers stay on board.

### Proportional attribution in the delay tree
When a sector inherits knock-on delay, the minutes are shared among the roots in proportion to their share of the inbound arrival delay; if the aircraft made up time in the air, all roots shrink equally; extra delay gained in the air becomes a root of its own. This conserves minutes exactly (tested) and needs only local information at each step, which keeps the recursion simple. *Rejected:* last-in-first-out or "largest root first" allocation, which give different but no more defensible answers and are harder to test. *Limitation:* if a sector's inbound times are unusable, its whole delay becomes one "unattributable" root (25 events, 443 minutes in the default build) rather than guessing.

### What-if as a replay, not a model
The buffer analysis replays every usable aircraft-day with the same new delays and the same actual block times against a stretched timetable, so the only thing that changes is the buffer. The zero-buffer replay reproduces actual punctuality exactly, which validates the replay. *Trade-off:* it assumes new delays and block times would not change with a later schedule (later departures meet different ATC and weather), and it only drops whole aircraft-days with bad data, so it covers 46,522 of 47,182 operated sectors.

### Latest message wins for ACARS
Duplicates and next-day corrections are resolved with `qualify row_number() over (partition by flight, event order by received_at desc) = 1`. *Trade-off:* a late wrong message would override a right one; a stricter design would keep a correction log and validate each correction.

### Quarantine, do not repair
Flights whose ACARS sequence is impossible keep their departure time (still trustworthy) but get no arrival time, so they never count towards arrival punctuality and the next sector's knock-on delay is marked unknown. *Rejected:* imputing the arrival from the scheduled block time, which would invent data in exactly the cases where something went wrong.

### UK time without ICU
DuckDB's time-zone support needs the ICU extension, which may need a download. The BST rule (last Sunday in March to last Sunday in October) is a 10-line macro; because the airline flies 06:00-22:00, a date-level test is exact. Unit tests cover winter, summer and the change day.

### CUBE and ROLLUP instead of GROUPING SETS
The scorecard, multiplier and chains marts use `cube(...)` and the cause and UK261 marts `rollup(...)`, which are shorthands for the grouping sets needed. SQLFluff's DuckDB dialect does not parse the explicit `grouping sets (...)` form, and a lint-clean project matters more than the spelling.

### Incremental fact with a lookback
`fct_flights` is incremental with `delete+insert` on `flight_id` and re-processes the last `incremental_lookback_days` (3) days, because ACARS corrections arrive a day late and delay codes are often entered the next morning. *Trade-off:* corrections older than the lookback need a full refresh.

## Testing strategy

| Kind | Examples |
|---|---|
| Generic data tests (71) | keys unique and not null, relationships to airports and aircraft versions, accepted values, custom `non_negative`, `within_range`, `unique_combination` |
| Singular tests (9) | decomposition equals generator truth; minutes conserved in the delay tree; zero-buffer replay equals reality; buffers monotonic; UTC round trip; SCD2 tiling; scorecard reconciles to the fact; quarantined arrivals excluded; ROLLUP total equals the tree |
| Unit tests (6) | delay-code mapping, latest message wins, BST conversion (including the change day), knock-on vs new split, gaps-and-islands, UK261 eligibility |

## Known limitations and next steps

- **No recovery actions:** real controllers swap aircraft, cancel to recover and call standby crews; the simulation and the what-if do not.
- **Crew is not modelled:** crew duty limits and crew connections are a major source of knock-on delay in practice.
- **Cost of a buffer is one number:** replace `schedule_hour_cost_gbp` with real ownership, crew and slot costs, and add revenue lost when a longer day no longer fits a rotation.
- **Targeted buffers by route:** the next step is buffering only the turns after the highest-multiplier sectors (early, fog-prone or ATC-constrained departures) and comparing against the uniform strategies.
- **Dashboard:** the marts are ready for a BI tool; the charts here are static PNGs.

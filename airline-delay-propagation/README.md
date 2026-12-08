# ✈️ Airline Delay Propagation Analysis

A year of operations for **Cairnline**, a fictional UK regional airline flying 28 turboprops and jets on 134 sectors a day from six bases (Edinburgh, Glasgow, Aberdeen, Inverness, Manchester and Belfast City). Built in SQL with dbt and DuckDB, the project rebuilds what happened to every flight from messy operational feeds (aircraft ACARS messages, duty managers' delay codes, the published schedule, weather reports, bookings) and answers the question operations directors actually ask: **where does our delay start, how far does it travel, and what would it cost to stop it?** A recursive delay tree traces every late minute back to the event that caused it, and a recursive replay tests longer turnarounds before anyone changes the timetable.

![Knock-on delay builds through the day](docs/delay_by_hour.png)

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph raw["raw (generated in SQL)"]
        S[seeds: airports, fleet,<br/>base moves, lines of flying]
        W[raw_weather<br/>hourly METAR-style]
        P[raw_flight_schedule<br/>local HH:MM]
        O[raw_oooi_events<br/>ACARS out/off/on/in]
        C[raw_delay_codes<br/>IATA-style codes]
        B[raw_bookings]
    end
    subgraph staging
        SO[stg_oooi_events<br/>dedup + corrections]
        SS[stg_flight_schedule<br/>BST-aware UTC]
        SC[stg_delay_codes]
    end
    subgraph intermediate
        FT[int_flight_times<br/>+ quarantine]
        RO[int_rotations<br/>knock-on vs new delay]
        AT[int_delay_attribution<br/>recursive delay tree]
        CH[int_delay_chains<br/>gaps and islands]
        WX[int_weather_at_departure<br/>ASOF join]
    end
    subgraph marts
        F[fct_flights<br/>incremental]
        D[dim_aircraft SCD2,<br/>dim_date, dim_airport]
        M[scorecard, routes, causes,<br/>multiplier, buffer what-if,<br/>UK261, coding quality]
    end
    O --> SO --> FT --> RO --> AT --> F
    P --> SS --> RO
    C --> SC --> AT
    W --> WX --> F
    B --> F
    RO --> CH
    F --> M
    D --> F
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Analyst · **Stack:** SQL (dbt 1.12 + DuckDB): recursive CTEs, window functions, gaps-and-islands, ASOF joins, CUBE/ROLLUP, QUALIFY, incremental models, a type 2 dimension, dbt unit tests; SQLFluff; Python only for the seed builder and charts.

## 🧩 The problem

Regional airlines live and die by punctuality: an aircraft flies eight sectors a day with 25 to 50 minute turns, so a 40-minute fog delay at Aberdeen at 06:30 can still be making the last Manchester departure late at 20:00. Industry reports (EUROCONTROL's CODA) put "reactionary" knock-on delay at roughly 40 to 45% of all delay minutes. Delay codes are supposed to show where delay starts, but they are typed by busy duty managers and are often wrong or missing. The questions for Cairnline's operations director:

1. How much of our delay is new, and how much is just the aircraft arriving late?
2. Which causes, airports and times of day create the delay that spreads furthest?
3. Would longer turnarounds pay for themselves, and where should the buffer go?
4. How exposed are we to UK261 compensation, and is our fleet plan making it worse?
5. Can we trust our own delay codes?

## ✨ Features

- **Everything generated in SQL** so `dbt build` alone creates the data: 365 days (a `days` var scales it), 48,910 scheduled sectors, 195,472 ACARS messages, 173,376 weather reports, 20,449 delay codes. Fog forms overnight at fog-prone airports in winter and lifts mid-morning; storms raise gusts most at exposed island airports; aircraft go into maintenance checks and go unserviceable; the operation itself is simulated with a recursive CTE.
- **Realistic dirty data, cleaned in staging:** duplicated ACARS messages, two Manchester Dash 8s whose units stamped local time during BST (corrected next day), missing OFF/ON pairs, impossible IN-before-ON sequences (quarantined), uncoded and miscoded delays, stale booking snapshots, missing weather hours.
- **UK clock handling without a time-zone database:** a macro computes the last Sundays of March and October, so local timetable times convert to UTC correctly either side of the clock changes (unit-tested on the change day).
- **Delay decomposition:** for every sector, departure delay is split into knock-on (`min(delay, inbound arrival + minimum turn - scheduled departure)`) and new delay, from ACARS times alone.
- **Recursive delay tree:** each late minute is attributed to the root event that caused it (new delay with its coded cause, delay picked up in the air, or unattributable bad data), carried along each aircraft's day in proportion to its share of the arrival delay. Minutes are conserved exactly.
- **Turnaround what-if:** a recursive replay of every aircraft-day with stretched schedules, for "every turn" and "first turn only" strategies at 0 to 20 extra minutes; the 0-minute replay reproduces reality exactly (tested).
- **Gaps-and-islands delay chains:** runs of consecutive late departures per aircraft, and whether the day recovered.
- **ASOF join** to the latest weather report at departure (reports have gaps, so exact-hour joins would drop flights).
- **UK261 exposure:** 3-hour arrival delays and short-notice cancellations, banded by distance, split into payable and exempt using the dominant root cause, so a 3-hour delay that began with morning fog is correctly exempt.
- **Delay-code audit:** codes compared with the knock-on delay measured from ACARS.
- **Dimensional model:** incremental `fct_flights` (re-processes a lookback window for late corrections), `dim_aircraft` as a type 2 dimension of base moves, `dim_date`, `dim_airport`, and exposures for the review pack and finance provision.

## 🚀 Quick start

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/dbt build --profiles-dir .            # seeds, 40 models, 80 data tests, 6 unit tests
.venv/bin/dbt build --profiles-dir . --vars '{days: 1095}'   # three years instead of one
.venv/bin/sqlfluff lint models tests
.venv/bin/pip install matplotlib && .venv/bin/python scripts/make_charts.py
duckdb target/warehouse.duckdb -c "select * from marts.mart_turnaround_buffer_whatif"
```

A full build of one year takes 5.7 seconds on an Apple M2 (three years, 146,730 sectors: 7.2 seconds).

## 📊 Key insights

All numbers come from querying the built marts.

**1. 44% of delay is knock-on, and it builds through the morning.** Of 356,452 minutes of departure delay, 157,265 (44.1%) were the aircraft arriving late. First departures of the day have none; by 09:00 knock-on is already half of all delay, and departure punctuality drops from 89.0% at 06:00 to 83.9% at 09:00. Network arrival OTP15 for the year is 88.3%, with 3.5% of sectors cancelled.

![On-time arrivals by base](docs/otp_by_base.png)

**2. Early delays and the hard-to-control causes travel furthest.** One minute of root delay causes 1.76 minutes in total on average, but a minute lost before 09:00 becomes 2.15 minutes, against 1.19 after 18:00. Weather (2.28x) and technical faults (2.15x) are both long and early; passenger and baggage delays (1.17x) are short and get absorbed by the next turn.

![Delay multiplier by cause](docs/multiplier_by_cause.png) ![Delay multiplier by time of day](docs/multiplier_by_time.png)

**3. Fog is the single biggest weather lever.** Departures in visibility under 800 m left on time 37.5% of the time, against 87.9% in good conditions, with 34 minutes of new delay on average. Gusts of 45 kt or more cancel 60% of sectors.

**4. Buffers work but are expensive; put them where delay starts.** Replaying every aircraft-day:

| strategy | buffer | OTP15 | gain | knock-on cut | added fleet hours/day | annual cost* | cost per OTP point |
|---|---|---|---|---|---|---|---|
| every turn | +5 min | 89.60% | +1.23 pp | 24.7% | 9.2 | £2.01m | £1.63m |
| every turn | +10 min | 90.43% | +2.06 pp | 42.0% | 18.3 | £4.02m | £1.95m |
| first turn only | +5 min | 88.62% | +0.25 pp | 4.9% | 1.4 | £0.32m | £1.27m |
| first turn only | +10 min | 88.82% | +0.45 pp | 8.9% | 2.9 | £0.63m | £1.41m |

*At an assumed £600 per added aircraft-and-crew hour (the `schedule_hour_cost_gbp` var). The first point of OTP is cheapest when the buffer goes on the first turn, where the multiplier is highest; each further point costs more under both strategies.

![Turnaround buffer trade-off](docs/buffer_tradeoff.png)

**5. The fleet plan, not the weather, drives payable compensation.** UK261 exposure for the year is £6.60m payable plus £12.18m exempt (weather and ATC). Of the payable part, £3.98m comes from 280 sectors cancelled for an unserviceable aircraft with no spare: 152 of them are Edinburgh's E195 lines, which have no spare aircraft of that type (a further 120 sectors there were lost to planned maintenance checks). A spare or wet-leased E195 at Edinburgh is the clearest single fix in the data. Technical delays cause 34 of the 63 flights that arrived 3+ hours late (£421,960 payable).

**6. Most bad days stay bad.** 3,495 runs of consecutive late departures; a single late sector recovers the same day 80% of the time, but once five sectors in a row are late, only 37% recover before the aircraft's last flight.

**7. The delay codes are mostly right, but not right enough to steer by.** 95.2% of late departures were coded and 93.5% of measured knock-on minutes were coded 93 (rotation); 121 flights had real knock-on delay coded as something else, and 1,832 root events carried no code at all (12,148 minutes). Delay codes alone would understate knock-on delay; ACARS-based decomposition should be the source of truth.

![Monthly on-time arrivals](docs/otp_by_month.png)

Example: worst routes (`select * from marts.mart_worst_routes`, first five rows):

```text
rank  route    flights  OTP15  p90 arr delay  block overrun  knock-on min/flight  worst month
1     MAN-BHD  730      82.0%  30.0           22.2%          4.88                 2026-11 (74.1%)
2     IOM-BHD  365      82.5%  29.9           3.2%           6.14                 2026-08 (70.0%)
3     SYY-INV  365      83.8%  31.0           2.0%           8.31                 2026-11 (70.4%)
4     LSI-INV  365      84.1%  30.0           4.0%           7.87                 2026-11 (74.1%)
4     MAN-IOM  1095     84.1%  27.0           19.2%          4.28                 2026-08 (77.2%)
```

MAN-BHD overruns its scheduled block time on 22% of flights (Manchester taxi times and holding), so its fix is a longer block time; the Inverness island returns are late because of what happened earlier in the day.

### Caveats

The data is synthetic: the generator encodes plausible mechanisms (fog, storms, ATC constraint, technical faults, minimum turns) with made-up rates, so the numbers show the method, not real UK performance. The what-if assumes new delays would not change with a longer schedule, and the cost per hour is an assumption to replace with the finance team's figure.

## 🏗 Project structure

```
airline-delay-propagation/
├── seeds/                  # airports, aircraft, base moves, lines of flying (+ _seeds.yml)
├── models/
│   ├── generated/          # SQL data generator: weather, plan, recursive actuals, raw feeds
│   ├── staging/            # cleaning, dedup, BST conversion, code mapping (+ unit tests)
│   ├── intermediate/       # times, rotations, delay tree, chains, ASOF weather (+ unit tests)
│   └── marts/              # fct/dim models, 12 analysis marts, exposures (+ unit test)
├── macros/                 # deterministic random draws, UK clock rules, UK261 bands,
│   └── tests/              #   what-if shift; generic tests (non_negative, within_range, ...)
├── tests/                  # 9 singular tests (truth match, conservation, reconciliation)
├── scripts/                # build_seeds.py, make_charts.py
├── docs/                   # ARCHITECTURE.md and charts
├── dbt_project.yml, profiles.yml, requirements.txt, .sqlfluff, Makefile
```

## 🎯 Skills demonstrated

- **Analytical SQL at depth:** recursive CTEs for simulation, attribution and what-if replay; window functions (lag, first_value, running ranks); gaps-and-islands; ASOF joins; CUBE and ROLLUP with `grouping()`; QUALIFY; quantiles.
- **Turning messy operational data into trusted numbers:** deduplication, late corrections, time-zone faults, quarantine of impossible records, and a test proving the cleaned decomposition matches ground truth on all 47,016 checkable flights.
- **Answering the business question, not just describing data:** root causes, propagation multipliers, a costed what-if with two strategies, compensation liability and a concrete fleet recommendation.
- **Analytics engineering practice:** layered dbt project, incremental fact, type 2 dimension, exposures, 80 data tests plus 6 unit tests, zero-violation SQLFluff, and reproducible synthetic data at configurable scale.
- **Honest communication:** costs stated as assumptions, caveats on synthetic data, and a note where the delay codes cannot be trusted.

## 🧪 Running tests

```bash
.venv/bin/dbt build --profiles-dir .
```

`dbt build` runs 80 data tests and 6 unit tests alongside the models. Highlights: derived knock-on and new delay match the generator's ground truth exactly; every sector's attributed minutes sum to its departure delay; the zero-buffer replay reproduces actual punctuality; buffers never reduce punctuality or cost less; local schedule times round-trip to UTC across the clock changes; the type 2 dimension has no gaps or overlaps; the scorecard reconciles to the fact table; quarantined arrivals never count towards OTP. Unit tests cover delay-code mapping, latest-message-wins deduplication, BST conversion on the change day, the knock-on/new split, gaps-and-islands chains and UK261 eligibility.

## 📄 License

MIT. Cairnline is a fictional airline; the data is generated, and airport locations are approximate.

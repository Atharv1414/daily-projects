# Architecture

## Shape of the project

Four layers, each with one job, built by `dbt build` from nothing but SQL.

```mermaid
flowchart TB
    subgraph generated [generated — the dataset, written in SQL]
        RE[raw_booking_events]
        RU[raw_units]
        RP[raw_parks]
        RC[raw_rate_cards]
        RS[raw_season_weeks]
    end
    subgraph staging [staging — clean, typed, one row per thing]
        SE[stg_booking_events]
        SU[stg_units]
        SP[stg_parks]
        SC[stg_rate_cards]
        SN[stg_season_nights]
    end
    subgraph intermediate [intermediate — the hard joins, done once]
        IV[int_booking_versions]
        IC[int_booking_current]
        IN[int_booking_nights]
        IU[int_unit_nights]
    end
    subgraph marts [marts — grains a business asks questions at]
        DP[dim_park] & DG[dim_unit_grade] & DD[dim_date]
        FB[fct_booking] & FO[fct_occupancy_night] & FP[fct_pace_weekly] & FC[fct_cancellation_curve]
        MS[mart_stranded_nights] & MY[mart_yield_summary]
    end
    generated --> staging --> intermediate --> marts
```

Grains, stated once so nothing downstream has to guess: `fct_booking` is one row per booking as it stands; `fct_occupancy_night` is park × grade × night; `fct_pace_weekly` is park × season × trading week × weeks before arrival; `fct_cancellation_curve` is park × season × season band × notice band; `mart_yield_summary` is every combination of park, grade and month, including the totals.

## Key decisions

### The source is an event log, and the history is rebuilt from it

The reservation platform publishes created, amended and cancelled events. There is no current-bookings table anywhere in the raw layer, because real reservation feeds do not have one, and the modelling problem is more interesting without it: nearly every question the revenue team asks is an as-at question.

`int_booking_versions` turns the log into a gap-free slowly-changing history with `lead()`: each event's version is valid until the next event for that booking, and the last is valid to 2099. "What was on the books on 1 May?" then becomes `valid_from <= '2026-05-01' and valid_to > '2026-05-01'`, which the pace model leans on 27 times per trading week.

Ordering is `event_at, event_id`, not `event_at` alone: an amendment can arrive with a timestamp at or before the creation it amends, and the id breaks the tie in the order the source system issued them. There is a unit test for exactly that case.

- **Rejected: a dbt snapshot.** Snapshots record what the warehouse saw when it last ran, so the history would start the day the project was built and would have a hole wherever a run was missed. The event log already carries the true times; deriving the history from it is both complete and reproducible.
- **Rejected: keeping only the current state** and treating amendments as updates. It is half the data model and loses every question worth asking.

### Pace is the centrepiece, and it is a spine joined to validity windows

`fct_pace_weekly` crosses every park and trading week with 0 to 26 weeks before arrival, giving a snapshot timestamp, and left-joins the version history on the validity window. A booking counts towards a snapshot if the version live at that moment was on the books — so an amendment that added two nights shows up from the moment it was made, and a cancellation removes the booking from every later snapshot while leaving the earlier ones intact. That is what makes the curve a true picture of what the business knew at the time.

The final position is carried across the snapshots with `max(...) filter (where weeks_out = 0) over (partition by ...)` rather than a self-join, and a singular test asserts the percentage of final is exactly 100 at week zero, which catches any drift in that window frame.

- **Trading weeks run Saturday to Saturday,** not ISO Monday weeks, because that is how a park's trade is organised: `stay_date - (day_of_week + 1) % 7`.
- **"Same point last year" is 364 days back,** not one calendar year, so that a Saturday changeover lines up with a Saturday changeover and the August bank holiday with the August bank holiday.

### Price is joined point-in-time, and spread across nights by list rate

A guest who booked in August 2025 holds the rate card that was published then, even though they arrive after the October repricing. `int_booking_nights` therefore joins the rate card on `booked_on between valid_from and valid_to` — the booking date, not the stay date — and a unit test pins that behaviour with two cards and one guest.

The booking's money is then allocated to its nights in proportion to each night's list rate, so a stay that straddles the end of the school holidays carries its discount where it was really given, and ADR by season band means something. A singular test reconciles the allocation back to the booking value within a penny per night; without it, any revenue figure taken at the night grain is a different number from the one at the booking grain, and a dashboard that shows both loses its audience.

- **Rejected: ASOF join.** DuckDB has one and it reads beautifully for exactly this, but SQLFluff's DuckDB dialect does not parse it, and a lint rule that has to be switched off for one join is a worse trade than an explicit range predicate.

### Capacity is real, and overbooking is shown rather than hidden

Occupancy divides by lettable units for nights the park is open, which is why `int_unit_nights` exists: a tenth of the holiday homes are owner-occupied and never let, and Hollin Edge is open eleven months while the coastal parks are open eight.

The group sells by grade rather than by unit and knowingly takes more bookings for a grade than it has units of it at peak, moving guests up on arrival. Occupancy is therefore capped at capacity, with the overhang in `units_overbooked` beside it (3.9% of nights sold) and a test that holds it under 5%. The alternative — printing 117% occupancy — is how a mart stops being believed.

### One governed KPI model, not four dashboard queries

`mart_yield_summary` computes every level — park, grade, month, season and the totals — in a single `grouping sets` query from the same rows and the same expressions, with `grouping()` flags so a dashboard can filter to the level it wants. A singular test asserts that each park's season total equals the sum of its months, which `grouping sets` makes a property of the model rather than a hope.

Mixed grains are handled by stacking night-grain and booking-grain measures in one `union all` with zeros in the other's columns, so occupancy (nights) and length of stay (bookings) can be aggregated side by side without a fan-out join inflating either. Averages that must be weighted — length of stay, lead time — are carried as weighted sums and divided at the end, because an average of averages across months is not the average.

### Stranded nights are a gaps-and-islands problem

Runs of consecutive full nights are labelled with the classic difference of two row numbers, and the length of the runs either side of a gap decides whether the gap is strandable. A one or two-night gap between full weeks cannot be sold to anybody wanting a normal stay; a three-night gap is a short break somebody would take. Twenty-one such gaps in 2026, worth 51 unit-nights.

### Generating the data was the fiddliest part

Two findings worth keeping, both caught by a test or a figure that looked wrong:

- **DuckDB's `hash(n, 'salt')` is not an independent draw per salt.** Two "independent" coin flips salted that way came out perfectly anti-correlated, which quietly put every booking of one season at one end of the arrival range. The `rnd()` macro hashes the salted value again, and the fix is documented where it is used rather than in a commit message.
- **Clamping a bell curve into the season is not the same as drawing from the season.** The first version pulled out-of-season arrivals to the nearest open night and piled a year of stranded demand on to the opening and closing weekends — 90% occupancy in the quietest weeks of the year. Demand is now drawn by inverse-CDF sampling: every open night carries a weight (its season band, trebled on the Saturday changeover), and a booking is placed by drawing a point on the cumulative weight and finding the night it lands in. Each booking also picks a lettable unit at random, so parks and grades get trade in proportion to what they have to sell.

The raw layer is deliberately awkward in the ways a real feed is: one event in fifty is re-sent byte for byte, the channel arrives in mixed case and is sometimes missing, and some amendments are stamped after the guests arrived. Each of those has a test that proves it was handled rather than tolerated.

## Testing

26 models and 68 tests, all run by `dbt build`:

- **Generic schema tests** on keys, nullability, accepted values and relationships. One of them earned its keep immediately: `unique_stg_units_unit_id` failed on the first run because the unit id formula allowed park 3's 120 caravans to collide with its touring pitches.
- **13 unit tests** with hand-written fixtures for the logic that is easy to get subtly wrong: re-sent deliveries, an amendment that arrives before its creation, an event dated after arrival, allocation across a peak/mid boundary, the old rate card held through a later stay, Saturday weeks, twelve pods with fourteen bookings, and a single empty night between full weeks.
- **Eight singular tests**, two of them reconciliations between marts: night revenue sums back to booking value, and park season totals equal the sum of their months. The others cover history gaps, occupancy against capacity, the overbooking tolerance, stays inside the park season, the pace model reaching 100% at week zero, and no re-sent event surviving.

SQLFluff runs over `models`, `tests` and `analyses` with zero violations. Two rules are switched off in `.sqlfluff` with reasons: column ordering (unit-test fixtures read better grouped by meaning) and unused aliases (a table alias on a `values` clause is how its columns are named).

## Limitations and next steps

- **Two seasons only.** Pace against last year works; pace against a three-year trend, or a forecast of where a week will land, needs more history than the generator produces.
- **No unit-level assignment.** Bookings are held at park and grade, which is how the group sells, but it means stranded nights can only be found where a whole grade is full. At unit level the number would be larger and the gaps easier to act on.
- **No forward-looking position.** Both seasons are complete, so the marts explain how the book filled rather than what is still to come. A live feed would want the same models with the snapshot date pinned to today and the final position replaced by a forecast.
- **Pace is arrivals-based.** A booking is counted in the week it arrives, so a fortnight's stay sits entirely in its first week. Spreading nights across the weeks they fall in would be more accurate for occupancy pace and less recognisable to the revenue team, who talk in arrival weeks.
- **No dashboard.** The marts are built for one, the exposures name the two that would exist, and the README's tables are the queries behind them; the front end itself belongs in a separate project.

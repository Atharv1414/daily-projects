# ⛺ Holiday Park Booking Pace and Yield

A dbt and DuckDB warehouse for Wrackwater Bay Holiday Parks, an invented UK operator with four parks and 676 pitches and holiday homes. It answers the two questions a park group's Monday revenue meeting runs on — *are we ahead of last year?* and *where is the money leaking?* — from a log of 50,941 booking events that has no table of current bookings in it at all.

The headline it produced: **this season's revenue is 6.2% up on last, and every penny of it is price.** Nights sold were flat (109,410 against 108,626, with occupancy down from 67.2% to 66.9%) while the average rate rose 6.7% — the published rate card went up 6.2%.

## 🏛 Architecture

```mermaid
flowchart LR
    E[raw_booking_events<br/>created, amended, cancelled] --> S[stg: de-duplicated,<br/>channel tidied]
    I[raw_units, raw_parks<br/>raw_rate_cards, raw_season_weeks] --> S
    S --> V[int_booking_versions<br/>gap-free history]
    V --> C[int_booking_current]
    C --> N[int_booking_nights<br/>priced night by night]
    S --> A[int_unit_nights<br/>what there was to sell]
    V --> P[fct_pace_weekly<br/>on the books, week by week]
    N & A --> O[fct_occupancy_night]
    V --> X[fct_cancellation_curve]
    O --> G[mart_stranded_nights]
    O & C --> Y[mart_yield_summary<br/>governed KPIs, grouping sets]
    Y & P & X & G --> D[Revenue meeting pack]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** BI Developer · **Stack:** SQL (dbt 1.12 + DuckDB): event-sourced slowly-changing history, point-in-time rate cards, pace snapshots, window functions, gaps-and-islands, `grouping sets`, `qualify`, recursive CTEs, inverse-CDF sampling, SQLFluff, 68 tests

## 🧩 The problem

A holiday park sells the same week over and over, a year in advance, and can never sell it again once it has gone. The revenue team therefore does not ask what it sold last week; it asks what is on the books for a week that has not happened yet, and how that compares with the same point last year. Three things make it hard:

- **The source has no current state.** The reservation platform publishes events — created, amended, cancelled — and nothing else. The books as they stood on 1 May are not written down anywhere.
- **The price depends on when the booking was taken,** not when the guest stays. A family who booked in August 2025 holds the old rate card through a stay in August 2026.
- **The questions cross grains.** Occupancy is per unit per night, revenue is per booking, cancellations are per event, and a dashboard that mixes them loses its audience the first time somebody adds up the columns.

## ✨ Features

- **Booking history reconstructed from events:** every version of every booking with the window of time it was the truth, gap-free, so "what was on the books eleven weeks out?" is one predicate.
- **Pace curves** for every park and Saturday trading week, at 27 weekly snapshots on the way to arrival, each beside the same week of the previous season.
- **Point-in-time pricing:** the rate card in force on the booking date, applied night by night, with the money spread across the nights in proportion to each night's list price — and a test that it adds back up to the penny.
- **A governed KPI layer** computed once with `grouping sets` for park, grade, month and season together, so a park's season total always equals the sum of its months.
- **Honest capacity:** occupancy capped at what there is to sell, with grade-level overbooking carried in its own column rather than hidden in a figure over 100%.
- **Stranded nights** found with gaps-and-islands: single empty nights wedged between full ones that nobody can book for a normal stay.
- **The cancellation curve** by how much notice was given, which is what justifies a deposit policy.
- **Everything generated in SQL.** `dbt build` alone creates 38,000 bookings, 50,941 events, 676 units and two seasons of trade. No seeds, no Python, no downloads.

## 🚀 Quick start

```bash
python3.13 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
dbt build --profiles-dir .
duckdb target/warehouse.duckdb -c "select * from marts.mart_yield_summary where is_all_parks = 1"
```

To build a bigger group, raise the one variable that drives demand:

```bash
dbt build --profiles-dir . --vars '{booking_count: 250000}'
```

## 📊 Key insights

All figures below come from querying the built marts. The data is synthetic but the engineering is not: these are the queries a revenue analyst would run.

### The season is up 6.2%, and it is all rate

```text
 season | occupancy | revenue      | ADR    | RevPAN | discount | cancelled | lead days
--------+-----------+--------------+--------+--------+----------+-----------+----------
   2025 |    67.22% |  £7,280,454  | £69.35 | £46.62 |    5.79% |    10.17% |     103.2
   2026 |    66.92% |  £7,733,395  | £73.99 | £49.51 |    5.75% |    10.24% |     103.4
```

Revenue per available night is up 6.22%, the average rate is up 6.7%, and the published rate card went up 6.2%. Capacity was unchanged at 156,171 unit-nights and occupied nights fell by 462, so the group grew by charging more for the same trade — worth knowing before anyone credits a marketing campaign.

### Pace: ahead on money, flat on nights, all season long

Nights and revenue on the books at each point before the week starts, group-wide:

| Weeks before arrival | Nights 2026 | Nights 2025 | Nights vs last year | Revenue vs last year | % of final (2026) |
|---:|---:|---:|---:|---:|---:|
| 26 | 27,261 | 26,959 | +1.1% | +4.4% | 27.5% |
| 20 | 37,339 | 37,087 | +0.7% | +4.6% | 37.7% |
| 12 | 53,059 | 51,978 | +2.1% | +7.1% | 53.6% |
| 8 | 62,478 | 61,044 | +2.3% | +7.8% | 63.1% |
| 4 | 74,553 | 73,575 | +1.3% | +6.9% | 75.3% |
| 0 | 99,026 | 97,574 | +1.5% | +7.3% | 100.0% |

Half the book is sold inside twelve weeks and a quarter inside four, which is what a deposit policy and a late-deal budget have to be built around. The revenue gap opens up by eight weeks out and then narrows slightly — late bookings carry the biggest discounts.

### Where the yield is

```text
 park                | occupancy | ADR     | RevPAN | revenue
---------------------+-----------+---------+--------+-----------
 Glencarron Shore    |    76.88% |  £78.20 | £60.12 | £1,406,175
 Wrackwater Bay      |    69.09% |  £82.00 | £56.65 | £2,489,608
 Saltmere Sands      |    72.68% |  £74.41 | £54.09 | £2,664,704
 Hollin Edge         |    51.46% |  £57.60 | £29.64 | £1,172,908

 grade   | occupancy | ADR     | RevPAN
---------+-----------+---------+--------
 LODGE   |    66.84% | £160.34 | £107.18
 CARAVAN |    67.96% |  £88.83 |  £60.37
 POD     |    65.78% |  £59.48 |  £39.13
 TOURING |    66.04% |  £33.09 |  £21.85
```

Saltmere Sands takes the most money and Glencarron Shore earns the most per available night. Hollin Edge is the outlier: it is open eleven months instead of eight, so its denominator includes a winter nobody books, and judging it on occupancy against the coastal parks is a category error. It is also the only park whose season dates are worth reviewing — 24% occupancy in November at £34 a night does not cover a warden.

### The month that pays for the year

```text
 month    | occupancy | ADR     | RevPAN
----------+-----------+---------+--------
 2026-04  |    75.64% |  £78.39 |  £59.30
 2026-07  |    88.52% |  £79.55 |  £70.42
 2026-08  |    96.10% | £105.80 | £101.67
 2026-09  |    72.02% |  £62.13 |  £44.75
 2026-11  |    24.68% |  £34.59 |   £8.53
```

August runs at 96% and earns twelve times what November does per available night. The April figure is the interesting one: 76% occupancy at £78 is Easter priced like summer and selling like it.

### What falls over, and how late

```text
 notice given    | cancellations | value released
-----------------+---------------+----------------
 0-1 weeks       |           663 |       £301,704
 1-4 weeks       |           520 |       £230,632
 4-12 weeks      |           684 |       £318,020
 over 12 weeks   |           260 |       £110,094
```

A tenth of bookings are cancelled, and £302,000 of them come apart inside the last week, when a peak-season pitch cannot realistically be sold again. That is the number a deposit or a cancellation waiver has to be weighed against.

### Nights nobody can buy

Twenty-one gaps of one or two nights sat between full weeks in 2026, worth 51 unit-nights. Small in money, but each one is a night that cannot be sold at any price to a guest wanting a normal stay, because the week either side is gone — the mechanical cost of Saturday-to-Saturday changeovers. Flexible arrival days on those exact weeks is a change that costs nothing to try.

### Data quality, visible rather than silent

- 1,028 re-sent deliveries collapsed into the events they duplicated, and 537 events dated after the guests arrived held out of the revenue marts.
- 3.9% of nights sold are grade-level overbooking: the group knowingly sells more lodges than it has at peak and moves guests up. Capped in the mart, reported beside it, and tested to stay under 5%.

## 🏗 Project structure

```text
holiday-park-yield/
├── models/
│   ├── generated/      # the whole dataset, written in SQL: events, units, rate cards, calendar
│   ├── staging/        # de-duplication, cleaning, Saturday trading weeks
│   ├── intermediate/   # booking version history, nights sold, nights available
│   └── marts/          # dimensions, facts, pace, cancellations, stranded nights, KPI layer
├── tests/              # eight singular tests, including two reconciliations
├── analyses/           # the three queries behind the tables above
├── macros/             # rnd(), pence_to_pounds(), schema naming
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Modelling an event-sourced system:** building the slowly-changing history the source does not keep, and using it to answer as-at questions that a bookings table cannot.
- **SQL that earns its place:** `qualify` for de-duplication, window functions with `filter` for pace and final positions, gaps-and-islands for stranded nights, recursive CTEs for the calendar, `grouping sets` for a governed KPI layer, inverse-CDF sampling to generate demand that matches capacity.
- **Point-in-time correctness:** a rate card joined on when the booking was taken, and revenue allocated across nights by list price so that the discount sits where it was given.
- **Tests that reconcile rather than decorate:** night revenue adds back to the booking value, park totals equal the sum of their months, the pace history has no gaps, and occupancy can never exceed capacity.
- **Metrics a business would recognise:** ADR, RevPAN, pace, pickup, STLY, length of stay, lead time, cancellation curve — and knowing which of them is being gamed when occupancy is quoted on its own.
- **Reading the numbers, not just producing them:** separating rate growth from volume growth, and spotting that one park's weak occupancy is its season length rather than its trade.

## 🧪 Running tests

```bash
sqlfluff lint models tests analyses      # zero violations
dbt build --profiles-dir .               # 26 models and 68 tests
```

The 68 tests are generic schema tests, 13 dbt unit tests with hand-written fixtures (including an amendment that arrives before its creation, a stay straddling the end of the school holidays, and twelve pods with fourteen bookings), and eight singular tests that reconcile the marts to one another.

## 📄 License

MIT. Wrackwater Bay Holiday Parks, its parks, guests and rate cards are invented.

# 🎬 Screen Rights Availability

A PostgreSQL 17 database for Lanternfield Pictures, an invented UK film and TV distributor. It knows what the company has bought, what it has sold and what it promised not to do, and answers the question its sales team asks all day: *can I sell this film to this broadcaster, in these countries, for these dates?* The answer takes 3 ms over 90,000 combinations of title, country and medium, and the database itself makes it impossible to sell the same exclusive rights twice.

## 🏛 Architecture

```mermaid
flowchart LR
    A[Rights bought<br/>from producers] --> G[(Availability grid<br/>title x country x medium)]
    D[Deals and holdbacks] --> C[(Claims<br/>no clashes allowed)] --> G
    G --> Q[What can I sell?<br/>When is it free?<br/>What is in the way?]
    C --> R[Broadcast reports<br/>and runs used]
    C --> P[Producers' share<br/>of each payment]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** SQL / PostgreSQL 17 (date multiranges, exclusion constraints, GiST, recursive CTEs, PL/pgSQL, transition-table triggers, `SKIP LOCKED`, partitions, row-level security), SQLFluff, SQL assertion tests

## 🧩 The problem

A distributor doesn't sell a film. It sells *pay television, in the Nordics, from November 2027, for a year, exclusively*. Each title is cut into hundreds of pieces like that, and the pieces interact:

- contracts name regions ("Europe", "World excluding North America") that overlap without matching;
- an exclusive licence rules out all others, but shared ones can sit side by side;
- a buyer may insist on a **holdback**: "while we show it, keep it off free television";
- the company's own rights run out, and sometimes start again after a gap.

Many distributors track this in spreadsheets. Selling the same rights twice means refunds and lawsuits. Not noticing that rights are free means lost sales.

## ✨ Features

- **Double selling is impossible,** enforced by one exclusion constraint that covers exclusive, shared and held-back rights together. It holds even against a hand-typed `insert`.
- **Refusals that help:** which countries, which days, why, and which deal is in the way.
- **Search by region, medium and dates,** and "when is the next free year in all of these countries?"
- **Holds:** an offer reserves the rights for a few days, then lets go.
- **Early endings, extensions and lapsed acquisitions,** each putting exactly the right days back on sale, and refusing to strand a licence already sold.
- **Broadcast checks:** showings outside a licence, and more runs than were paid for.
- **Producer statements:** each payment split to the penny, with advances recouped first.
- **Team privacy:** sales teams see all availability but only their own deals.

## 🚀 Quick start

You need PostgreSQL 17. Nothing has to be running: the scripts start a throwaway server and delete it afterwards.

```bash
PG_BIN=/opt/homebrew/opt/postgresql@17/bin ./scripts/test.sh    # migrate, seed, test, race
PG_BIN=/opt/homebrew/opt/postgresql@17/bin ./scripts/bench.sh   # full library and the output below
```

## 📟 Example output

From `scripts/bench.sh` on an Apple M2 laptop: 370 films and seasons, 4,000 attempted deals.

**When is this title free?** Countries with the same answer share a line.

```text
> select * from availability_of(…, 'EUROPE', 'SVOD', true, '2027-01-01');   -- The Crooked Garden 54

 media_code |                 countries                 |                       free
------------+-------------------------------------------+---------------------------------------------------
 SVOD       | DK FI IS NO SE                            | {[2027-01-01,2027-11-11),[2028-11-10,2037-11-12)}
 SVOD       | AT BE CH CZ DE ES GR HU IT LU NL PL PT RO | {[2027-01-01,2037-11-12)}
 SVOD       | FR                                        | {[2030-01-19,2037-11-12)}

> select next_window(…, 'NORDICS', 'SVOD', 365, true, '2027-01-01');
 [2028-11-10,2037-11-12)
```

**Why can't I sell it?** A three-year exclusive for all European subscription services:

```text
                         reason                         | media_code |   countries    |          days           | other_deal_id
--------------------------------------------------------+------------+----------------+-------------------------+---------------
 sold exclusively to another licensee                   | PAYTV      | DK FI IS NO SE | [2027-11-11,2028-11-10) |          3853
 exclusive wanted, but a shared licence is already sold | SVOD       | FR             | [2027-01-01,2030-01-01) |          2846
 sold exclusively to another licensee                   | SVOD       | DK FI IS NO SE | [2027-11-11,2028-11-10) |          3853
```

So the salesperson can offer the rest of Europe today, or the Nordics from November 2028.

**What does the producer get?** The £60,000 advance is earned back before anything is paid.

```text
  quarter   | received | producer_share | recouped | payable
------------+----------+----------------+----------+----------
 2025-10-01 | 13000.02 |        9750.02 |  9750.02 |     0.00
 2026-01-01 | 28750.02 |       31312.53 | 31312.53 |     0.00
 2026-04-01 | 28750.02 |       52875.05 | 52875.05 |     0.00
 2026-07-01 | 28750.02 |       74437.56 | 60000.00 | 14437.56
 2026-10-01 | 17500.00 |       87562.56 | 60000.00 | 13125.00
```

### Numbers

Of 4,000 attempts, 2,370 were signed and 321 put on hold. 941 were refused because the rights weren't held and 368 because they clashed with another deal. Each took 3.1 ms on average, grid update included, and the integrity checks found nothing wrong afterwards.

"Which titles are free, exclusively, for all of 2027 and 2028?"

| Asking for | Titles free | Rebuild the grid from contracts | Stored grid, no GiST index | **Stored grid with GiST** |
|---|---:|---:|---:|---:|
| UK, subscription streaming | 219 | 116.7 ms | 7.0 ms | **3.0 ms** |
| Nordics, free television | 231 | 118.7 ms | 7.9 ms | **3.5 ms** |
| Continental Europe, all subscription | 63 | 125.5 ms | 10.2 ms | **9.6 ms** |
| World, all media | 0 | 140.4 ms | 23.1 ms | **22.5 ms** |

Storing the grid is what matters. (A query that filtered contracts by country first would do better than the rebuild column, which works out every title.) The indexes halve the narrow searches salespeople actually make and do nothing for "the whole world", which has to read most of the table. They cost 14 MB beside a 10 MB table.

In 4,302 reported showings, 84 fell outside any licence, and 8 of 570 run counts were over their limit.

## 🏗 Project structure

```text
screen-rights-availability/
├── db/
│   ├── migrations/     # V001 to V011: 1,600 lines of SQL and PL/pgSQL
│   └── seed.sql        # a repeatable library, built through the real functions
├── tests/              # 138 assertions in ten files, plus helpers and a fixture
├── scripts/
│   ├── test.sh         # throwaway server: migrate, seed, test, race
│   ├── race.sh         # concurrent buyers and hold sweepers
│   └── bench.sh        # the numbers above
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Modelling a tangled business rule as data:** regions, exclusivity and holdbacks reduced to one table and one constraint.
- **Modern PostgreSQL:** multirange arithmetic, `range_agg` and `range_intersect_agg`, GiST over mixed columns, generated columns, statement triggers with transition tables.
- **Correctness under concurrency:** ordered row locks, a constraint as backstop, `SKIP LOCKED` workers, and a test that races real sessions.
- **Advanced queries:** relational division, recursive run counting where window functions give the wrong answer, grouping sets, running totals with recoupment.
- **Performance judged by measurement,** including where an index doesn't help.
- **Security:** row-level security tied to the login, narrow `security definer` functions, and tests that try to get round them.

## 🧪 Running tests

```bash
make test                                             # 138 assertions and the race
pip install -r requirements.txt && make lint          # SQLFluff
```

Every test file runs in a transaction that is rolled back, on top of a seeded library.

## 📄 License

MIT. Lanternfield Pictures, its titles and its customers are invented.

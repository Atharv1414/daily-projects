# 🧑‍💼 Recruitment ATS Database

An applicant tracking system for **Larkspur Talent**, a fictional UK recruitment agency, built entirely in PostgreSQL 17. It runs the whole hiring process: candidates and their skills, vacancies with knock-out questions, a pipeline that only moves the way the process allows, interviews that can never be double-booked, offers that cannot over-fill a role, placement fees with early-leaver rebates, and six-month fee ownership between recruiters. On top of that it has candidate search and matching, duplicate detection and merging, UK GDPR retention, an equal-opportunities fairness check, row-level security for recruiters and client hiring managers, and the reports a recruitment business runs on. 2,377 lines of SQL in ten migrations and a seed, and 137 SQL assertions.

## 🏛 Architecture

```mermaid
flowchart LR
    APP[App / API<br/>sets ats.user_id] --> FN[PL/pgSQL functions<br/>submit · move · schedule · offer · match · merge]
    FN --> T[(Tables with constraints,<br/>exclusion ranges, triggers)]
    RLS{{Row-level security<br/>recruiter · hiring manager}} -.-> T
    T --> RPT[Reporting views<br/>funnel · durations · fees · fairness]
    T --> MV[[Materialised<br/>pipeline board]]
```

Design decisions, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer (database engineering) · **Stack:** SQL / PostgreSQL 17 (PL/pgSQL, `btree_gist` exclusion constraints, `pg_trgm`, full-text search, JSONB, row-level security, materialised views), SQLFluff, Bash test runner

## 🧩 The problem

A recruitment agency's database is full of rules that are easy to break and expensive when broken: a candidate moved straight from "applied" to "hired", an interviewer booked into two rooms, two candidates accepting the last opening, a colleague claiming the fee on a candidate someone else introduced last month, a hiring manager reading CVs the agency never sent them, CVs kept years past their retention date. The business question: **can the database itself make these mistakes impossible, while still giving recruiters fast search, sensible matches and honest reports?**

## ✨ Features

- **Pipeline as a state machine**: allowed moves live in a `stage_transition` table; a trigger blocks direct updates; `move_application()` keeps a `tstzrange` stage history that an exclusion constraint keeps gap-free and non-overlapping. Hiring and offers are system-only moves.
- **Knock-out screening** from JSONB rules (`{"question": "years_experience", "op": "gte", "value": 3}`), validated on save; failing applicants are rejected at once with the reason. No right to work in the UK is always a knock-out.
- **Interviews**: exclusion constraints stop interviewer and candidate double-booking (cancelled interviews free the slot); bookings must be 08:00-18:00 UK time on a working day (bank holidays from a table); `free_slots()` finds times when a whole panel is free; scorecards flag panels that disagree by 2+ points.
- **Offers and placements**: offers within the salary band (+10%); accepting locks the requisition so the last opening is never filled twice, withdraws other offers and tells everyone else the role is filled; fee generated from the client's rate; 100/50/25% rebates for leavers in weeks 0-4/4-8/8-12; `expire_offers()` uses `SKIP LOCKED`.
- **Fee ownership**: introducing a candidate claims them at that client for six months (`daterange` + exclusion constraint); a colleague's introduction is refused; the placement fee is credited to the owner.
- **Search and matching**: weighted full-text search (headline above CV) with `websearch_to_tsquery`; a skills tree with a recursive closure, so asking for "Programming languages" finds Rust and Go; scored matching (skills, salary, notice, location) with must-haves.
- **Duplicates**: generated normalised email (Gmail dots and +tags) and E.164 phone columns; trigram name similarity; `merge_candidates()` moves applications, interviews, ownership and skills safely.
- **Privacy**: `retention_sweep()` anonymises expired candidates without a live application but keeps the history for reporting; equal-opportunities answers sit in a table no application role can read.
- **Fairness check**: shortlisting rates by gender per client with small-number suppression, the four-fifths impact ratio and a two-proportion z-test.
- **Row-level security**: recruiters see their team's vacancies and the whole candidate database; hiring managers see only their own vacancies and only candidates shortlisted for them; reporting sees aggregates only.
- **Reports**: funnel with `GROUPING SETS`, stage durations in working days (percentiles), time to hire and fill, recruiter fees with year-to-date running totals and rank, stalled applications, job-search episodes (gaps and islands), a concurrently refreshed materialised pipeline board.

## 🚀 Quick start

Needs PostgreSQL 17 client and server binaries (`initdb`, `pg_ctl`, `psql`). Nothing is installed globally: the scripts start a throwaway cluster in a temporary folder.

```bash
PG_BIN=/opt/homebrew/opt/postgresql@17/bin ./scripts/test.sh            # migrations + 3,000-candidate seed + tests
PG_BIN=/opt/homebrew/opt/postgresql@17/bin SEED_CANDIDATES=20000 ./scripts/bench.sh   # timings, race demo, reports
pip install -r requirements.txt && sqlfluff lint db tests                # lint
```

The application sets who it is acting for on each request, then calls the functions:

```sql
select set_config('ats.user_id', '7', true);
select submit_application(4211, 18, 'headhunted', '{"years_experience": 6}', 7);
select schedule_interview(9302, 31, '2027-03-02 10:00 Europe/London', 60, 'technical');
select * from free_slots(array[31, 32], '2027-03-02', 60);
select * from match_candidates(18, 10);
```

## 📊 Key insights

All real output from `scripts/bench.sh` with 20,000 seeded candidates (Apple M2). The seed runs the data through the real functions, so every rule is applied to 14,301 applications.

**Indexes, proved with `EXPLAIN ANALYZE`** (best of five, planning + execution):

| Query | Without index | With index |
|---|---|---|
| Full-text CV search | 6.235 ms (Seq Scan) | 0.898 ms (Bitmap Index Scan, GIN) — **6.9x** |
| Fuzzy name lookup (trigram) | 18.849 ms (Seq Scan) | 2.929 ms (Bitmap Index Scan, GIN trigram) — **6.4x** |
| Pipeline for one requisition | 0.539 ms (Index Scan) | 0.292 ms (Index Only Scan) — **1.8x** |

**Two candidates accept the last opening at the same moment.** Session A holds its transaction open for a second; session B waits on the requisition's row lock and then finds its offer already withdrawn:

```text
  session A placed: 604
  session B: ERROR:  offer 754 is withdrawn
 status | filled | openings
--------+--------+----------
 filled |      1 |        1
```

**Funnel totals and time in each stage:**

```text
 applied | screened | shortlisted | interviewed | offered | hired | applied_to_hire_pct | offer_acceptance_pct
---------+----------+-------------+-------------+---------+-------+---------------------+----------------------
   14303 |     8725 |        3809 |        2270 |     754 |   604 |                4.22 |                 80.1

    stage    | periods | median_working_days | p90_working_days
-------------+---------+---------------------+------------------
 applied     |   14303 |                   2 |                3
 screening   |    8725 |                   3 |                5
 shortlisted |    3809 |                   4 |                7
 interview   |    1796 |                   6 |               10
 offer       |     754 |                   2 |                4
```

Interview is the slowest stage (median 6 working days; 1 in 10 take 10 or more), so that is where a recruiter's chasing pays off. Headhunted candidates accept 86.0% of offers against 69.0% for careers-site applicants.

**Fairness check.** The seed plants one bias: Thistlegate Software shortlists women at a lower rate. The view finds it, and only it:

```text
            client            | gender | applicants | shortlist_rate_pct | adverse_impact_ratio | p_value | adverse_impact_flag
------------------------------+--------+------------+--------------------+----------------------+---------+---------------------
 Kestrel Point Energy         | woman  |        563 |               23.8 |                 0.84 |  0.1330 | f
 Marlow & Fenn Logistics      | woman  |        521 |               25.3 |                 0.84 |  0.2731 | f
 Thistlegate Software         | man    |        570 |               28.6 |                 0.92 |  0.0020 | f
 Thistlegate Software         | woman  |        576 |               12.8 |                 0.41 |  0.0000 | t
```

A first version compared each group with the best-performing group; on the 3,000-candidate test seed that raised six false alarms, because the luckiest group became the yardstick. Testing each group against everyone else at the client, and requiring both a ratio under 0.8 and p < 0.05, leaves only the planted bias. (Thistlegate men show p = 0.002 because they are compared with a pool dragged down by the bias, but their ratio of 0.92 is fine.)

**Duplicates.** Of 387 planted re-registrations, 348 pairs are found by phone (written five different ways), plus 67 pairs by similar name with the same area, salary expectation and notice period, for a person to review.

## 🏗 Project structure

```text
recruitment-ats-database/
├── db/
│   ├── migrations/V001__foundation.sql … V010__row_level_security.sql
│   └── seed.sql                      seed_demo_data(n): deterministic, messy synthetic data
├── tests/
│   ├── 00_helpers.sql, 01_fixture.sql  assertion helpers and a small known world
│   └── test_*.sql                    10 files, 137 assertions
├── scripts/test.sh, scripts/bench.sh   throwaway clusters for tests and benchmarks
├── docs/ARCHITECTURE.md
├── requirements.txt, .sqlfluff
```

## 🎯 Skills demonstrated

- **Relational design that enforces the business**: CHECK, foreign keys, partial unique indexes, generated columns, and exclusion constraints on time ranges (`tstzrange`, `daterange`, `btree_gist`).
- **Concurrency**: row locks in a fixed order, constraint-based (not check-then-insert) conflict prevention, `SKIP LOCKED`, a demonstrated race.
- **PL/pgSQL**: a state machine with guard triggers, transaction-local settings, custom SQLSTATEs callers can handle.
- **Advanced SQL**: recursive CTEs with cycle detection, `GROUPING SETS`, ordered-set aggregates, window functions (running totals, ranks, gaps and islands), JSONB rules, full-text ranking, trigram similarity, statistics in SQL (`erfc` p-values).
- **Security and compliance**: row-level security with security-definer helpers, special category data isolation, UK GDPR retention, the four-fifths rule.
- **Testing and measurement**: 137 assertions in rolled-back transactions against a seeded database, reconciliation tests between views and independent calculations, `EXPLAIN ANALYZE` before and after each index.

## 🧪 Running tests

```bash
PG_BIN=/opt/homebrew/opt/postgresql@17/bin ./scripts/test.sh
sqlfluff lint db tests
```

Each test file runs in its own transaction after the helpers and fixture, and is rolled back, so tests never affect each other. CI runs the same script on PostgreSQL 17.

## 📄 License

MIT. See [LICENSE](LICENSE). Larkspur Talent and its clients are not real; every person, phone number and email address is generated.

# 🗓 School Timetable Solver

A back-end service that builds a **secondary school's weekly timetable**: every lesson for every class gets a period and a room, with no teacher, class or room booked twice. It also plans **daily cover** when teachers are off sick, and **repairs** a published timetable after a mid-year change without reshuffling the whole school. The solver is written from scratch in C#: a greedy construction followed by simulated annealing with three kinds of move, on a state that is always free of clashes. A small ASP.NET Core API stores each solve as an immutable version that has to be published before staff see it, and a background worker runs solves from a bounded queue.

## 🏛 Architecture

```mermaid
flowchart LR
    TT[Timetabler] -- PUT school data / POST solve / publish / plan cover --> API[ASP.NET Core minimal API<br/>API-key auth, role policies, OpenAPI]
    ST[Staff portal] -- read group and teacher timetables --> API
    API --> SCH[SchoolService<br/>validation + fingerprint]
    API --> SOL[SolveService<br/>idempotency keys]
    SOL -- job id --> Q[SolveRequests<br/>bounded Channel, 503 when full]
    Q --> W[SolveWorker<br/>BackgroundService, cancel, crash recovery]
    W --> S[Domain: Solver<br/>greedy + simulated annealing]
    S --> C[TimetableChecker<br/>independent re-check]
    API --> TS[TimetableService<br/>publish, views, diff]
    API --> CS[CoverService] --> CP[CoverPlanner<br/>Hungarian matching per period]
    SCH & W & TS & CS --> DB[(SQLite, WAL<br/>migrations, triggers, partial unique index)]
```

More detail, including the trade-offs, in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs + OpenAPI, `System.Threading.Channels`, `BackgroundService`, Microsoft.Data.Sqlite (WAL, migrations, triggers), xUnit + `WebApplicationFactory`

## 🧩 The problem

Hollinsford Academy (fictional) is an 11-16 school with **30 tutor groups** (Years 7 to 11, six forms each), **49 teachers**, **3 cover supervisors** and **39 rooms**, eight of them specialist (labs, ICT suites, art, music, drama, technology, sports). The week is 5 days of 6 periods, with a break after period 2 and lunch after period 4. Every group is taught **every period** of the week, which is what makes school timetabling hard: there is no free space to move a lesson into, so any change means swapping something else out.

In Years 10 and 11 students choose options. Each option block releases a whole year group at once and splits it across six classes, six teachers and six rooms, so one "lesson" ties up 12 people and 6 rooms at the same time.

The timetabler's questions:

1. **Can every lesson be placed with no clashes?** (Hard constraints: no teacher, class or room double-booked; part-time staff only when they are in; labs for science, the sports hall for PE; doubles never across break or lunch.)
2. **How good is the timetable for people?** (Soft constraints, weighted: the same subject twice in a day for a class, idle gaps in a teacher's day, more than five lessons a day, Maths and English after lunch, teachers walking between rooms.)
3. **When something changes in February, how few lessons have to move?**
4. **Who covers an absent teacher today, fairly?**

## ✨ Features

- **Domain model with validation up front.** `ProblemValidator` checks references (every teacher, room and group exists; teachers are qualified for each class, including each class inside an option block) and counting bounds that prove a problem impossible before any search runs (a group with 31 periods of lessons, a teacher teaching more periods than they are in school, an option block needing more labs than exist).
- **Compiled instance.** The problem is turned into integer arrays once, with the legal starts of each lesson worked out from the week shape, breaks and teacher availability.
- **Always-feasible search state.** `Schedule` only ever holds clash-free placements; a lesson is either placed or unplaced, and unplaced lessons carry a heavy penalty (weighted by how many classes they contain, so an option block is never sacrificed for a single lesson).
- **Incremental scoring.** Costs are cached per teacher-day and per group-day. A move marks the days it touches, applies its changes, re-scores only those days and either commits or undoes from an undo log. About **4 million proposed moves a second** on a laptop.
- **Three moves:** relocate (to a free start), **block swap** (move a lesson and shift whatever its classes were doing there into the slot it left; covers single-single, double-double and double-for-two-singles, and works for option blocks), and **eject** (force a lesson in, knock out the few lessons in the way, re-place them where they fit).
- **Minimal-perturbation repair.** Re-solving with a base version keeps every lesson that still fits where it was, then adds a penalty for each lesson that moves.
- **Independent checker.** `TimetableChecker` re-scores and re-checks a timetable from its public form (string ids, dictionaries, no shared code with the fast path). The solver refuses to return anything it rejects, the API refuses to publish anything it rejects, and tests prove the two scores agree.
- **Daily cover planner.** Lessons are matched to staff by the **Hungarian algorithm**, batch by batch in period order. Cover supervisors go first (up to 5 periods a day). A teacher covers at most one lesson a day and only if they still keep two free periods (their protected planning time). The cost rises with the cover each teacher has already done since 1 September, read from the database, so cover is shared fairly. Subject specialists are preferred. Anything left goes to supply.
- **API and persistence:**
  - schools stored with a **SHA-256 fingerprint** of their data; every timetable records the fingerprint it was solved against, and a draft solved against older data cannot be published (409);
  - **immutable versions** enforced by triggers; status can only move forward (draft → published → archived); **at most one published timetable** per school, enforced by a partial unique index; publishing archives the old version in the same transaction;
  - solves run from a **bounded `Channel`** (back-pressure: 503 when full), with **idempotency keys**, progress written back while running, **cancellation** of queued or running jobs, and **crash recovery** (jobs left `running` go back to the queue on start-up);
  - cover plans are replaced per date in one transaction, so re-planning is idempotent; a unique index stops anyone being sent to two lessons that start in the same period.
- **CLI** with a demo, a benchmark and a JSON export of the generated school.

## 🚀 Quick start

```bash
cd school-timetable-solver
dotnet test -c Release                                   # 67 tests
dotnet run --project src/Timetabling.Cli -c Release -- demo
dotnet run --project src/Timetabling.Cli -c Release -- bench
dotnet run --project src/Timetabling.Api                 # http://localhost:5080, OpenAPI at /openapi/v1.json
```

The API seeds the demo school as `hollinsford`. Development keys: `timetabler-dev-key` (read and write) and `staff-dev-key` (read only); only their SHA-256 hashes are in `appsettings.json`. Replace them for anything real.

```bash
curl -H "X-Api-Key: timetabler-dev-key" -H "Idempotency-Key: autumn-2026-v1" \
     -H "Content-Type: application/json" -d '{"seed":42}' localhost:5080/schools/hollinsford/solves
curl -H "X-Api-Key: timetabler-dev-key" localhost:5080/solves/<job id>
curl -X POST -H "X-Api-Key: timetabler-dev-key" localhost:5080/schools/hollinsford/timetables/1/publish
curl -X PUT -H "X-Api-Key: timetabler-dev-key" -H "Content-Type: application/json" \
     -d '{"absent":["ENG1","SCI2","MAT3"]}' localhost:5080/schools/hollinsford/cover/2026-12-09
```

## 📟 Example output

Real output of `dotnet run --project src/Timetabling.Cli -c Release -- demo` (Apple silicon laptop, Release build):

```text
Hollinsford Academy (6-form entry): 30 groups, 49 teachers, 39 rooms, 684 activities (900 teacher-periods, 900 group-periods)

Greedy construction only
  unplaced activities   47
  soft penalty          968  (same subject twice a day 240, teacher gaps 268, over daily max 275, core after lunch 70, room changes 115)
  iterations            0 (0 accepted, 0 ejections)
  time                  0.02 s
  not placed            7D-PSHE-1, 7F-RE-1, 8A-RE-1, 8D-MUS-1, 8D-RE-1, 8E-PSHE-1, 8F-MFL-3, 9A-MUS-1, 9A-PSHE-1, 9B-COM-1, 9B-RE-1, 9C-MFL-1, ...

Construction + simulated annealing
  unplaced activities   0
  soft penalty          536  (same subject twice a day 84, teacher gaps 242, over daily max 0, core after lunch 104, room changes 106)
  iterations            2,000,000 (58,763 accepted, 171,345 ejections)
  time                  0.52 s

MAT1 stops working Friday afternoons:
  repair from current timetable  moved    8 of 684 activities, unplaced 0, soft penalty 597
  solve again from scratch       moved  651 of 684 activities, unplaced 0, soft penalty 628

7A   | P1             | P2             | P3             | P4             ‖ | P5             | P6
Mon  | Geography G13  | Maths G17      | Drama DRA01    | MFL G06        ‖ | Science LAB04  | Science LAB04
Tue  | Geography G13  | Maths G17      | English G01    | History G12    ‖ | MFL G06        | Science LAB02
Wed  | DT TEC02       | DT TEC02       | English G01    | Maths G17      ‖ | History G12    | Computing ICT02
Thu  | Art ART02      | Art ART02      | English G01    | Maths G17      ‖ | RE G14         | MFL G09
Fri  | PSHE G15       | Science LAB03  | Music MUS01    | English G01    ‖ | PE SPT02       | PE SPT02
```

What this shows:

- The **greedy baseline cannot finish**: with every group taught every period, it leaves 47 lessons with nowhere to go. Annealing places all 684 and cuts the soft penalty from 968 to 536 in half a second.
- **Repair beats re-solving by a wide margin for people**: when one teacher drops Friday afternoons, repair moves **8 lessons**; solving from scratch gives a timetable of similar quality but moves **651 of 684**, which would mean reprinting every student's timetable.

Real API session (`dotnet run --project src/Timetabling.Api`, then the curl calls above):

```text
POST /schools/hollinsford/solves      -> 202 {"status":"queued","iterations":2000000, ...}
GET  /solves/{id}                     -> {'status': 'succeeded', 'iterations': 2000000, 'bestCost': 536, 'timetableVersion': 1}
POST /schools/hollinsford/timetables/1/publish -> {"version":1,"archived":null}
PUT  /schools/hollinsford/cover/2026-12-09 {"absent":["ENG1","SCI2","MAT3"]}
     -> {'date': '2026-12-09', 'timetableVersion': 1, 'cost': 11, 'supplyNeeded': 0}
        activity   absent start length cover kind
        10A-SCI-1  SCI2   12    2      CS1   Supervisor
        11B-ENG-5  ENG1   12    1      CS2   Supervisor
        7C-MAT-1   MAT3   12    1      CS3   Supervisor
        10B-MAT-3  MAT3   13    1      CS2   Supervisor
        10D-ENG-3  ENG1   13    1      CS3   Supervisor
        11B-SCI-1  SCI2   14    2      CS1   Supervisor
        7A-ENG-4   ENG1   14    1      CS2   Supervisor
        8C-MAT-2   MAT3   14    1      CS3   Supervisor
        8A-SCI-3   SCI2   17    1      CS1   Supervisor
POST .../publish with the staff key   -> 403
```

Three teachers off on a Wednesday: nine lessons, all covered by the three cover supervisors (CS1 does exactly its 5-period cap: two doubles and a single), so no teacher loses planning time and no supply teacher is booked.

### Benchmark

`dotnet run --project src/Timetabling.Cli -c Release -- bench` (three seeds per school size, 2 million iterations, single thread):

| Forms | Activities | Method | Unplaced | Soft penalty | Time (s) |
|---:|---:|---|---:|---:|---:|
| 4 (seed 1) | 464 | greedy | 23 | 630 | 0.03 |
| 4 (seed 1) | 464 | annealing | 0 | 354 | 0.48 |
| 4 (seed 2) | 464 | greedy | 18 | 683 | 0.00 |
| 4 (seed 2) | 464 | annealing | 0 | 396 | 0.37 |
| 4 (seed 3) | 464 | greedy | 19 | 747 | 0.02 |
| 4 (seed 3) | 464 | annealing | 0 | 371 | 0.37 |
| 6 (seed 1) | 684 | greedy | 33 | 1052 | 0.00 |
| 6 (seed 1) | 684 | annealing | 0 | 655 | 0.41 |
| 6 (seed 2) | 684 | greedy | 40 | 1017 | 0.00 |
| 6 (seed 2) | 684 | annealing | 0 | 598 | 0.55 |
| 6 (seed 3) | 684 | greedy | 43 | 1083 | 0.00 |
| 6 (seed 3) | 684 | annealing | 0 | 610 | 0.36 |
| 8 (seed 1) | 904 | greedy | 55 | 1573 | 0.00 |
| 8 (seed 1) | 904 | annealing | 0 | 947 | 0.40 |
| 8 (seed 2) | 904 | greedy | 58 | 1376 | 0.00 |
| 8 (seed 2) | 904 | annealing | 0 | 743 | 0.39 |
| 8 (seed 3) | 904 | greedy | 58 | 1276 | 0.01 |
| 8 (seed 3) | 904 | annealing | 0 | 932 | 0.44 |

Every annealed timetable is complete and clash-free on all nine schools; greedy alone never is. Greedy times of 0.00 s are below the 10 ms the table rounds to.

## 🏗 Project structure

```text
school-timetable-solver/
├── Timetabling.slnx
├── src/
│   ├── Timetabling.Domain/        # no I/O, no packages
│   │   ├── Model.cs               # Week, Teacher, Room, Group, Activity, Session, weights
│   │   ├── ProblemValidator.cs    # references + counting bounds
│   │   ├── Instance.cs            # problem compiled to integer arrays, legal starts
│   │   ├── Schedule.cs            # clash-free state, incremental costs, undo log
│   │   ├── Solver.cs              # greedy construction + simulated annealing (relocate, block swap, eject)
│   │   ├── TimetableChecker.cs    # independent hard check and cost breakdown
│   │   ├── CoverPlanner.cs        # cover rules + Hungarian algorithm
│   │   ├── TimetableViews.cs      # group/teacher views, diff, console grid
│   │   └── SchoolGenerator.cs     # seeded 11-16 school with option blocks
│   ├── Timetabling.Application/
│   │   ├── Persistence/           # Database (migrations), TimetableStore (all SQL), V001/V002 .sql
│   │   └── Services/              # SchoolService, SolveService + SolveRequests, SolveWorker, TimetableService, CoverService
│   ├── Timetabling.Api/           # minimal API endpoints, API-key auth, problem-details errors
│   └── Timetabling.Cli/           # demo, bench, export
├── tests/Timetabling.Tests/       # 67 xUnit tests
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Algorithm design for a real NP-hard problem:** constructive heuristic, simulated annealing with problem-specific neighbourhoods, incremental (delta) evaluation with an undo log, and an honest baseline comparison.
- **Correctness you can trust:** an independent checker cross-checks the fast path; a brute-force oracle proves the annealer finds the true optimum on small cases; incremental scores are compared with full re-scores over thousands of random moves; the Hungarian algorithm is compared with brute force.
- **Service engineering:** layered solution (domain, application, API), dependency injection, options with validation, structured logging, RFC 9457 problem details, OpenAPI, role-based authorisation.
- **Concurrency and reliability:** a bounded `Channel` with back-pressure, a `BackgroundService` worker with per-job cancellation, idempotency keys, crash recovery, conditional updates and immediate transactions so racing requests cannot both win.
- **Data integrity in the database:** migrations, check constraints, triggers for immutability and forward-only status, a partial unique index for "one published version", a unique index that stops double-booked cover.
- **Domain understanding:** UK secondary timetabling (option blocks, doubles, specialist rooms, part-time staff) and cover practice (cover supervisors, protected planning time, fair rotation, supply as the last resort).

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

67 tests: week shape, validation and counting bounds; incremental cost against full re-score and the independent checker (3 seeds × 3,000 random moves); rollback; the demo school solved complete and clash-free and better than greedy; determinism; pinned lessons; room kinds and sizes; brute-force optimum on 4 small problems; minimal-perturbation repair against a fresh solve; cancellation and progress; Hungarian against brute force; cover rules (supervisors first, one lesson a day, protected planning time, fairness, option blocks, period caps); persistence (migrations, revisions, publish rules, immutability triggers, idempotency, full queue, cancellation, stale jobs, crash recovery, idempotent cover re-plans); and API tests through `WebApplicationFactory` (401/403/404/422, end-to-end solve → publish → views → cover, idempotency, OpenAPI).

## 📄 License

MIT. See [LICENSE](LICENSE). The school, staff and data are invented.

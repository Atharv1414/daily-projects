# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Api[Timetabling.Api]
        EP[Minimal API endpoints] --> AUTH[API-key handler<br/>timetabler / staff roles]
        EP --> ERR[ErrorHandler<br/>problem details]
    end
    subgraph App[Timetabling.Application]
        SCH[SchoolService] --> STORE
        SOL[SolveService] --> Q[SolveRequests<br/>bounded Channel]
        Q --> W[SolveWorker]
        W --> STORE
        TS[TimetableService] --> STORE
        CS[CoverService] --> STORE
        STORE[TimetableStore<br/>all SQL] --> DB[(SQLite WAL)]
    end
    subgraph Domain[Timetabling.Domain]
        V[ProblemValidator] --> I[Instance]
        I --> S[Schedule]
        S --> SV[Solver]
        SV --> C[TimetableChecker]
        CP[CoverPlanner + Hungarian]
        VW[TimetableViews]
    end
    EP --> SCH & SOL & TS & CS
    W --> SV
    TS --> C & VW
    CS --> CP
```

The domain project has no I/O and no package references, so the solver can be tested and benchmarked on its own and reused from the CLI. The application layer owns persistence and orchestration; the API is a thin HTTP shell.

## The search

```mermaid
flowchart LR
    P[Problem] --> VAL{Validate:<br/>references +<br/>counting bounds}
    VAL -- errors --> X[422 / ProblemException]
    VAL --> INS[Compile to arrays,<br/>legal starts]
    INS --> REF{Base version?}
    REF -- yes --> KEEP[Keep every lesson<br/>that still fits]
    REF -- no --> G
    KEEP --> G[Greedy: hardest first,<br/>cheapest feasible start]
    G --> SA[Simulated annealing<br/>relocate · block swap · eject]
    SA --> BEST[Best snapshot]
    BEST --> CHK{Independent check}
    CHK -- violation --> BUG[throw: never returned]
    CHK --> OUT[Timetable + cost breakdown]
```

### Representation

- Periods are numbered across the week (Mon P1 = 0 … Fri P6 = 29). An activity is placed by its first period; a double occupies two.
- Occupancy grids `teacherAt`, `groupAt` and `roomAt` hold the activity index in each (entity, period) cell, or -1. Because the state never contains a clash, each cell holds at most one activity, and checking a move is a few array reads.
- Cost is cached per **teacher-day** (gaps, over the daily maximum, room changes) and per **group-day** (same subject twice, core subjects after lunch), plus a per-activity term (unplaced penalty, moved penalty).

### Moves

| Move | What it does | Why it is needed |
|---|---|---|
| Relocate | Moves one lesson to a free legal start | Useful for teachers' gaps and rooms; rarely possible for a class because classes are timetabled every period |
| Block swap | Moves a lesson to a new start and shifts whatever its groups were doing in that window into the window it left, keeping their order | The workhorse. Handles single↔single, double↔double and double↔two singles, and option blocks (all six groups shift together) |
| Eject | Forces a lesson into a start, removes the lessons in its way (up to 3, or one per group plus one for an option block), then re-places them at a random free start | The only way to place an unplaced lesson when every period is full; creates chains that resolve over later moves |

Every move opens a transaction on `Schedule` (`BeginMove`), applies `Unplace`/`Place` operations that record an undo log and mark dirty days, asks for `Delta()`, then `Commit()` or `Rollback()`.

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Search method | Simulated annealing over a feasible partial state | Integer programming (CP-SAT, MIP); tabu search; genetic algorithms | No external solver dependency, explainable moves, and 0.5 s per solve. An exact model would prove optimality but needs a native solver package and minutes on a 684-lesson, 39-room instance. Tabu search would also work; SA needs less tuning. GAs struggle to keep hard constraints. |
| Hard constraints | Never violated in the state; unplaced lessons are penalised instead | Penalising clashes and letting the search walk through infeasible states | Any snapshot is a usable timetable, the checker can be strict, and the cost function stays simple. The price is that some moves are refused, which is why block swaps and ejections exist. |
| Unplaced penalty | 1,000 × periods × classes in the lesson | A flat 1,000 per lesson | With a flat penalty the search happily ejected a six-class option block to place one single lesson, then could never put the block back. Weighting by classes made all 684 lessons place reliably. |
| Room choice | Greedy per move: teacher's home room, else smallest room that fits, largest class first | A matching per period | Exact when room sizes are nested (they are here), far cheaper, and rooms are re-picked on every move. Recorded as a limitation. |
| Scoring | Incremental per teacher-day and group-day | Full re-score each move | Full re-score is ~O(teachers × periods) per move; the incremental version touches a handful of days, giving about 4 million proposed moves a second. Tests compare it with a full re-score and with the independent checker. |
| Correctness guard | A second scorer written separately (`TimetableChecker`) | Trusting the fast path | The fast path is where bugs hide (undo logs, cached costs). The checker uses dictionaries and string ids and shares no code with it. |
| Change management | Minimal-perturbation repair (keep what fits, penalise moves) | Solve again from scratch | On the demo, repair moved 8 lessons where a fresh solve moved 651 for a similar soft score. Schools care more about stability than a few penalty points. |
| Cover allocation | Hungarian algorithm per start period, in period order | A single min-cost flow over the day; plain greedy | Optimal within each period and simple to explain. A day-wide flow would also handle the coupling through daily caps; the coupling only matters when a daily cap is nearly reached. Plain greedy can give a lesson to the one person a later lesson in the same period needed. |
| Solve execution | One background worker draining a bounded `Channel` | A thread per request; unbounded queue | A solve uses a whole core; parallel solves would slow each other. A full queue returns 503 rather than accepting work it cannot do. |
| Versioning | Immutable versions + forward-only status, enforced in SQLite triggers and a partial unique index | Updating one "current timetable" row | Staff can always see what was published when, a draft can be compared with what is live, and the rules hold even for direct SQL. |
| Staleness | Fingerprint (SHA-256 of canonical JSON) stored on schools, jobs and versions | Timestamps | A draft solved against older data cannot be published, and a job queued before a data change fails instead of solving the wrong problem. |

## Data model

- `schools(id, name, problem_json, fingerprint, revision, …)`: revision only increases when the fingerprint changes (`ON CONFLICT … WHERE fingerprint <> excluded.fingerprint`).
- `solve_jobs(id, school_id, idempotency_key, status, seed, iterations, base_version, fingerprint, progress_iterations, best_cost, timetable_version, error, …)` with `UNIQUE(school_id, idempotency_key)`. State changes are conditional updates (`WHERE status = 'queued'`), so cancel and start cannot both win.
- `timetables(school_id, version, fingerprint, based_on, status, placements_json, cost_json, …)`: version allocated inside an immediate transaction; triggers block edits of the content, backwards status changes and deleting a published version; `CHECK (status <> 'published' OR unplaced = 0)`.
- `cover_assignments(school_id, cover_date, activity_id, absent_teacher, …, cover_teacher, kind)` with a partial unique index on `(school_id, cover_date, start_period, cover_teacher)` and a check that only supply rows have no cover teacher.

## Reliability

- **Back-pressure:** queue capacity from options (default 16). A refused job is marked cancelled so it never runs later.
- **Idempotency:** `Idempotency-Key` on `POST /solves` returns the original job (200) instead of queueing a second solve.
- **Cancellation:** queued jobs are cancelled by a conditional update; running ones through a per-job `CancellationTokenSource` that the solver checks every 1,024 iterations. A cancelled solve still returns its best clash-free timetable, though the worker does not store it.
- **Crash recovery:** on start-up, jobs left `running` go back to `queued` and every queued job is re-enqueued.
- **Progress:** written from the solver thread without blocking it (a write is skipped if the previous one has not finished).

## Known limitations and next steps

- Room assignment is greedy within a move; a bipartite matching per period would be exact for non-nested room sizes.
- One week only; many UK schools run a two-week timetable. Supporting it means allowing 10 days (the validator caps a week at 7) and mapping cover dates to week A or B.
- Cover is optimal per period, not across the whole day.
- No split sites (travel time between buildings) and no teacher preferences beyond availability; both would be new soft constraints in `Schedule` and the checker.
- SQLite suits a single school or a small trust; a multi-tenant service would move to PostgreSQL with row-level security per school.
- The solver is single-threaded. Independent restarts with different seeds would parallelise trivially across cores.

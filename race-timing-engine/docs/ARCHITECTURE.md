# Architecture

## What the engine is

A library and one command. Raw antenna reads and sync pulses go in; results, findings, live positions and a replayable archive come out. There is no server, no database and no network: a timing truck runs this on a laptop beside the finish gantry, and the only thing it must never do is lose a read or invent a time.

```mermaid
flowchart TB
    subgraph Inputs
        M[Mat reads<br/>tag, mat, antenna, RSSI, device time]
        S[Sync pulses<br/>true time vs device time]
        E[Entry list]
        K[Course: mats, distances,<br/>mandatory, re-read windows]
    end
    S --> CF[ClockModel::fit<br/>least squares, split at a step]
    M --> IP[IngestPipeline<br/>shard by hash of chip]
    CF --> IP
    IP --> CC[CrossingCollector<br/>reads to crossings per mat]
    CC --> CH[choose_chain<br/>whose race is this crossing?]
    K --> CH
    CH --> RB[ResultBuilder<br/>splits, chip/gun, estimates, status]
    E --> RB
    RB --> AU[audit<br/>five checks + notes]
    RB --> LB[Leaderboard<br/>Fenwick ranks, categories, teams]
    RB --> RL[relay_teams<br/>legs and handovers]
    M & S & E & K --> AR[(RaceArchive<br/>CRC32, atomic rename)]
    AR -.replay.-> IP
```

Layers, in dependency order: `clock` and `model` (domain) → `crossings` and `chain` (reconstruction) → `results` and `integrity` (judging) → `leaderboard`, `report`, `pipeline`, `snapshot` (interfaces and plumbing) → `simulator` (test data) → `apps/main.cpp` (CLI). Nothing in the lower layers knows about the ones above it, which is why the same checks can be re-run over a loaded archive without touching the ingestion code.

## Key decisions

### Milliseconds as integers, not seconds as doubles

Every time of day and duration is an `int64` count of milliseconds. Results are challenged, and "two engines agree to the millisecond" is a claim that can be checked; "the times differ in the sixteenth decimal place" is an argument. The arithmetic (differences, interpolation, pace) stays exact until it is printed. Rejected: `std::chrono` types, which would be more expressive but drag templates through every header and every serialised field for no gain in a program whose unit never changes.

### A stepped clock is fitted in pieces, not discarded

A single straight line from device time to true time is fitted by least squares over the sync pulses; the slope is the drift, the intercept the offset. One pair of pulses cannot separate the two, so a mat with one pulse is corrected for offset only and never counts as trustworthy.

When the worst residual exceeds 120 ms, one line is the wrong model: the clock stepped. The pulses are then split at the breakpoint that minimises the worse half, recursively, up to three pieces.

- **Why search every breakpoint rather than look for the biggest gap between consecutive pulses?** A step and a drift change look alike locally; fitting both halves and asking which split leaves the best worst-case is the thing we actually care about, and with ten pulses the search is free.
- **Why a minimum of four pulses per piece?** Two points lie on a line exactly. A search allowed to cut that finely would "explain" a thoroughly broken clock by chopping it into pairs, and then publish its times with confidence. Four is the smallest piece worth believing, and `ClockModel::RefusesAClockThatNoFewLinesCanDescribe` is the test that keeps it honest.
- **What this is worth:** 11,000 results. The alternative — refusing the mat — holds every runner who passed a mandatory timing point.

Limitation: the breakpoint can only fall on a pulse, so runners crossing in the gap between the last good pulse and the first after the step are corrected by the wrong piece, by up to the size of the step. More frequent pulses narrow that window; nothing in the model fixes it.

### Crossings are stamped at the first read, and clusters are closed late

A chip answers three to fifteen times per crossing across four antennas. Reads for one chip at one mat within that mat's re-read window are one crossing, stamped with the **earliest** read in the cluster: the line is crossed at the front of the cluster, and the strongest read happens a moment later, directly under the antenna. Using the strongest read would add a stride to every result.

Clusters are not closed on a timer. A mat that loses signal buffers and then sends a backlog, so a cluster stays open until a read arrives that is clearly later, or until the mats are declared finished. Closing early is the dangerous error: it splits one crossing into two, which looks exactly like a second lap, and then like a cloned chip. Reads that arrive after their cluster was published are counted (`late_reads`) rather than applied, because applying them would move a time that has already been given out; a high count means the window is too short for that mat.

### The chain picker, which is the heart of it

Given the crossings seen at each mat, which ones are *this runner's* race? The obvious rule — earliest read at each mat — fails badly, because chips are read where their owners never were: in bags by the gantry, on spectators in old numbers, or on a second runner in a cloned number. With that rule, hundreds of results had split times going backwards, four finished before they started, and 1,006 looked like cloned chips.

Instead every combination of crossings is enumerated (a mat may also be skipped) under one hard rule — times must increase along the course — and scored:

1. most timing points used;
2. fewest segments faster than anyone can run;
3. most raw reads behind the chosen crossings;
4. tightest in time.

Rule 3 is what actually separates a crossing from a stray: a runner crossing a mat is read fourteen times, a passing bag once, weakly. Rule 2 is a preference rather than a constraint on purpose — a chain that *must* contain an impossible segment is evidence about the runner, and forbidding it would quietly hide a cut course.

- **Why exhaustive search?** Six mats and at most five candidates each. The whole space is tiny, it is bounded, and the answer is the best one under the scoring rather than a greedy guess. A fast path handles the overwhelmingly common case — at most one crossing everywhere, in order — without entering the search at all.
- **Rejected: a Viterbi/HMM formulation** with transition probabilities from a pace model. More principled and better on paper for many-lap courses, but it needs a pace distribution fitted per runner from the very data being cleaned, and it turns a rule a timekeeper can read in a results card ("we took the better-read crossing") into a likelihood nobody can argue with.
- **Known failure:** two of 10,492 finishers had a finish taken from a stray read that beat the real one on these rules. Both appear in the flagged nine, so they reach a human, but the published time was wrong until then.

### Judging: publish with a label, rather than withhold

- A missing interior split is interpolated on distance between the measured mats either side and marked **estimated** (mean error 39 s against the truth). A missing start or finish has nothing to interpolate between and is never invented.
- A missed start mat falls back to **gun time**, which is never faster than the truth, and the result is marked **provisional**. It is deliberately *not* held for review: the right answer is already known, and burying a timekeeper in 40 cases where nothing can be learnt is how real cases get missed.
- `official()` means finished, nothing serious outstanding, and no part of the time worked out rather than measured. `JudgingPolicy` lets an organiser turn estimation off or refuse to publish provisional times at all; both are tested.

### Checks, separated into those that hold a result and those that do not

| Check | How | Held? |
|---|---|---|
| Missed mandatory mat | no read and nothing to interpolate, start mat excepted | yes |
| Impossible pace | a segment above the course's speed limit | yes |
| Pace out of keeping | a segment above 1.5× the **median of this runner's own** segments | yes |
| Cloned chip | a second set of crossings at 2+ mats, a consistent distance away | yes |
| Times out of order, finish before start | a safety net below the chain picker | yes |
| Untrusted mat clock | a clock no few lines describe | yes |
| Stray read | a surplus crossing at one mat | no, noted |

The pace-against-themselves check is the one that earns its place: four of the five course cutters caught are invisible to a world-record limit, because cutting three kilometres from a 21 km course leaves a perfectly runnable pace. The median, not the mean, because the cut segment is itself in the list and an average would be dragged towards it and excuse it.

The cloned-chip rule compares the **distance** between the two sets of crossings, ignoring sign, because the chain picker may take the second runner's crossing at one mat and the first runner's at another. Requiring two mats and a consistent distance cut false alarms from 1,006 to 7, at the cost of missing a clone that was only seen twice; requiring three mats would cut the seven further and start missing real ones. Nine cases in 12,750 was judged the right place to sit.

### Ingestion: sharded by chip, with back-pressure

Work is split by a hash of the chip number, not by mat. One chip then lands on one worker, so a crossing is built with no shared state and no lock held while clusters are updated. Splitting by mat is the obvious choice — one mat, one feed — but the finish mat produces as many reads as everything else together, so one thread would do all the work.

Hashing rather than taking low bits matters because bibs are issued in blocks: whole clubs, who often finish together, would otherwise land on one worker.

Each worker has a **bounded** queue. When one fills, the feeding thread waits. A timing truck has a few gigabytes, and a backlog that cannot be kept up with must slow the reader down, not be dropped or swallow the memory; `back_pressure_waits` makes that visible rather than silent.

Reads are handed over in chunks of up to 512 rather than one at a time. That was measured, not assumed: with a lock and a wake-up per read, the queue cost more than the clock correction and clustering together, one worker beat four, and eight were six times slower than one. With chunks, throughput rises from 11 to 21 million reads a second. Rejected: a lock-free ring buffer per shard, which would go faster still and is the wrong trade here — the engine already times a whole race in 30 ms, and a hand-written queue is the kind of code that is wrong in a way tests do not find.

### Live positions: a Fenwick tree over time buckets

During the race every finisher wants their place, and each finish moves every position behind it. Counting finishers into tenth-of-a-second buckets makes "how many are faster?" a prefix sum: 37 ns against 9,556 ns for re-sorting the field, and the gap widens with the field. Ties share the better place, as athletics requires, which falls out of not counting the runner's own bucket. The memory is fixed by the span, not the field size.

### An archive of raw reads, not of results

The archive holds the reads and sync pulses as they arrived. Re-running the engine over them reproduces all 12,750 results exactly. That is what answers a challenge weeks later — the answer is proved, not restated — and it means a fix to the engine can be applied to a race already run. Storing results instead would be smaller and would prove nothing.

The format is little-endian, versioned, with a CRC32 over the payload, written to a temporary file and renamed into place so a power cut leaves either the old archive or the new one. Every length read from the file is checked against what is left of it, so a corrupted archive is refused rather than trusted into a wild allocation. Rejected: Protocol Buffers or Cap'n Proto — a dependency and a build step for a format of five record types that has to be readable in ten years without them.

## Testing

107 GoogleTest cases, all run under AddressSanitizer and UndefinedBehaviorSanitizer in CI and locally, on Apple clang, GCC and Clang.

The simulator is the most valuable part of the test suite: it generates a believable bad race day — crowded starts, missed reads, stray reads, clock steps, cloned chips, course cutters, late and shuffled delivery — and **keeps the truth**. The engine never sees it, and the tests then assert on things worth asserting: that published chip times match the truth at the 99th percentile, that most course cutters are caught, that the stepped clock is repaired and the merely drifting clocks are not split, that no good mat is thrown away, and that worker count never changes an answer.

Deliberate failure tests: truncated, corrupted, empty and foreign archive files; a mat not on the course; chips not in the entry list; a tiny queue that forces back-pressure; a clock with one pulse; twenty candidate crossings at one mat.

## Limitations and next steps

- **No laps.** The chain picker assumes each mat is crossed once. A lapped course needs the expected lap count per mat and a chain that may use a mat several times, in order.
- **The step window.** Runners crossing between the last pulse before a clock step and the first after it are corrected by the wrong piece.
- **Stray reads can still win.** Two results in 10,492 had a finish taken from a stray. Antenna identity and read counts are used; RSSI is recorded but not yet part of the score, and a per-runner pace prior would probably settle the rest.
- **Not a live service.** The engine is a batch run over everything received so far. Positions are handed out incrementally, but there is no socket, no partial-results feed and no web output; those belong in a layer above this one.
- **Relay handovers are judged from leg times only.** A leg whose handover mat missed the incoming runner can look like an early handover; a handover zone of its own would settle it.
- **One course shape.** Mats are points on a line with distances. Out-and-back courses that reuse a gantry in both directions need the direction of travel, which antenna ordering could supply.

# 🔁 Kidney Sharing Matcher

Someone who needs a kidney often has a partner or friend willing to give one, but the two do not match. If two or three such pairs swap donors, everybody can be treated. This service decides **who should swap with whom** for a national scheme, following the five-step priority order published for the UK. Every plan comes with **a proof that no better plan exists**, which a separate, much simpler program checks before anything is saved.

All people, hospitals and tissue types are made up. This is a portfolio project: it is not connected to NHS Blood and Transplant and is not for clinical use.

## 🏛 Architecture

```mermaid
flowchart LR
    C[Hospitals] -->|register pairs| API[ASP.NET Core API]
    API --> DB[(SQLite)]
    DB --> G[Compatibility graph<br/>blood group, antibodies, past tests]
    G --> X[Exchange finder<br/>swaps, rings of three, chains]
    X --> O[Optimiser<br/>simplex + branch and bound<br/>five goals in order]
    O -->|plan + proof| V[Checker<br/>whole numbers only,<br/>shares no code]
    G --> V
    V -->|only if the proof holds| DB
    API -->|drop-out or failed blood test| F[Fallback planner<br/>keep the swap inside the ring]
    F --> DB
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (Microsoft.Data.Sqlite, STRICT tables, partial unique index, append-only triggers), xUnit + `WebApplicationFactory`. The optimiser is written from scratch, with no solver library.

## 🧩 The problem

Picking swaps by hand, or taking the best-looking one first, wastes kidneys. It is also not enough to count transplants, because **about half of the planned ones never happen**: someone falls ill, or a laboratory test finds a reaction that the records did not show. Published figures for the scheme's first 20 matching runs show 401 transplants identified; 209 had gone ahead, from 19 of those runs.

So the published UK order looks at how well a plan survives trouble before it looks at anything else:

1. the most **two-way swaps, or rings of three with a swap inside** that could go ahead alone;
2. then the most transplants;
3. then the fewest rings of three, which need six operations on one day;
4. then the most back-up swaps inside those rings;
5. then the highest score, for waiting time, hard-to-match patients, tissue match and age.

A later goal may never cost anything on an earlier one. If a hospital asks "why not my patient?", the scheme needs an answer better than "the computer said so".

## ✨ Features

* **Best possible, and proved.** The optimiser is exact. Its floating-point arithmetic is treated as a suggestion: the proof is made of whole numbers, and if it does not hold, nothing is saved.
* **An independent checker** in its own project, with no reference to the optimiser. Eleven tests try to get a false proof past it.
* **Swaps, rings of three, and chains** started by altruistic donors and ending on the waiting list.
* **Fallback planning.** When one person drops out, the swap inside the ring carries on and the others go back to the pool.
* **Failed tests are remembered**, so the same match is not offered again.
* **Evidence kept for good.** The exact pool and proof of each run are stored, cannot be edited, and can be checked again at any time.
* **Privacy.** A hospital sees its own people, and only the hospital names of the others.
* **Safe with many users.** One open run at a time, enforced by the database. Updates carry a version number, so two hospitals cannot act on old news.
* **Simulator** that runs the scheme for five years under three ways of choosing, with the same people and the same luck.

## 🚀 Quick start

```bash
cd kidney-sharing-matcher
dotnet build -c Release

dotnet run -c Release --project src/Kidney.Cli -- run        # one pool, its plan and its proof
dotnet run -c Release --project src/Kidney.Cli -- simulate   # five years, 40 times over (about 45 seconds)
dotnet run -c Release --project src/Kidney.Cli -- bench

# The API (the demo keys do not work in Production)
ASPNETCORE_ENVIRONMENT=Development dotnet run -c Release --project src/Kidney.Api --urls http://localhost:5141
```

In a second terminal:

```bash
N='X-Api-Key: demo-national'
T='A1 A2 B7 B8 DR1 DR4'
add() { curl -H "$N" --json "{\"id\":\"$1\",\"centre\":\"$2\",\"donorBlood\":\"$3\",\"donorTissue\":\"$T\",\"donorAge\":45,\"patientBlood\":\"$4\",\"patientTissue\":\"$T\"}" localhost:5141/entries; }
add P1 Ashport A B; add P2 Brackwell B A; add P3 Ashport B B

curl -H "$N" -X POST localhost:5141/runs                          # a ring of three
curl -H 'X-Api-Key: demo-ashport' localhost:5141/runs/1           # Ashport's view of it
curl -H "$N" -X POST localhost:5141/runs/1/verify                 # check the proof again
curl -H 'X-Api-Key: demo-ashport' --json '{"withdrawn":"P3"}' "localhost:5141/exchanges/1/failures?version=1"
```

The last call returns the swap that is still possible:

```json
{"id":1,"state":"reduced","version":2,"transplants":2,"gifts":[
  {"fromEntry":"P1","fromCentre":"Ashport","toEntry":"another centre","toCentre":"Brackwell"},
  {"fromEntry":"another centre","fromCentre":"Brackwell","toEntry":"P1","toCentre":"Ashport"}]}
```

## 📟 Example output

`run`, shortened:

```text
Pool      200 pairs, 8 altruistic donors, 3,558 possible matches, 2,451 possible exchanges
Solved    5 relaxed problems, 5767 pivots, 617 ms

  EffectivePairs            37   proof: 1 price list(s)
  Transplants              118   proof: 1 price list(s)
  FewerThreeWays           -30   proof: 1 price list(s)
  BackArcs                  28   proof: 1 price list(s)
  Score              4,718.787   proof: 1 price list(s)

  A0001 > P0016 > P0034 > waiting list   1 back-up arc(s)
  A0002 > P0130 > P0186 > waiting list   1 back-up arc(s)
  A0003 > P0159 > P0120 > waiting list   1 back-up arc(s)
  A0004 > P0071 > P0032 > waiting list   2 back-up arc(s)
  A0005 > P0018 > P0126 > waiting list   1 back-up arc(s)
  ...

Checker   proof holds, 12,255 inequalities in whole numbers, 64 ms
Size      6 KB as JSON

Compare   UK order 118, most transplants 125, highest score first 103
```

The UK order plans 118 transplants where 125 were possible. That is deliberate: it gives up seven on paper for plans that survive a drop-out.

### Does that trade pay off?

`simulate` runs 20 quarterly rounds, 40 times:

| Way of choosing | Planned | Done | Lost | Saved by a fallback | Hard-to-match patients treated |
|---|---|---|---|---|---|
| UK order | 1,294.3 | 619.8 | **52%** | **149.6** | 304.1 |
| Most transplants | 1,450.6 | **629.7** | 57% | 123.9 | **330.2** |
| Highest score first | 1,324.5 | 589.3 | 55% | 102.3 | 301.9 |

* Exact optimisation completes **30.5 more transplants** than picking the best score first (95% interval 25.8 to 35.2).
* In this model the UK order **does not** complete the most transplants. It loses fewer plans, but planning as many as possible still finishes 9.9 ahead (95% interval 5.9 to 13.8), about 1.6%.
* What the UK order buys is certainty: 156 fewer planned operations over five years, for almost the same number done. Whether that is worth 1.6% is a question for clinicians, not for the software. The result also depends on the chance of failure, which is an assumption here (see the architecture notes).

### Speed

Averages over ten made-up pools of each size, Apple silicon laptop:

| Pairs | Altruists | Possible exchanges | Solve, average | Solve, worst | Check the proof |
|---|---|---|---|---|---|
| 100 | 4 | 459 | 16 ms | 35 ms | 9 ms |
| 200 | 8 | 3,109 | 126 ms | 175 ms | 20 ms |
| 250 | 10 | 5,793 | 0.8 s | 4.6 s | 29 ms |
| 300 | 12 | 8,792 | 1.5 s | 2.4 s | 44 ms |

The real runs published for 2011 to 2013 had 176 to 233 pairs and far fewer possible exchanges (36 to 268), so these pools are harder than the real ones.

## 🏗 Project structure

```text
src/Kidney.Domain/         people, tissue types, scores, exchanges, goals, the proof format
src/Kidney.Optimiser/      simplex, trio rules, exact pricing, branch and bound
src/Kidney.Verification/   the independent checker
src/Kidney.Application/    scheme service, database, fallback planner, pool generator, simulator
src/Kidney.Api/            HTTP API and API keys
src/Kidney.Cli/            run, simulate, bench
tests/Kidney.Tests/        190 tests
```

## 🎯 Skills demonstrated

* **Algorithms:** a revised simplex method and branch and bound from scratch, with cutting planes, tie-breaking and vectorised inner loops.
* **Correctness:** certificates checked by independent code, comparison with brute force on 120 pools, and tests that attack the checker.
* **Turning published rules into software**, including a parity fact that cut one search from hundreds of branches to one.
* **API and data design:** optimistic concurrency, invariants enforced in the database, an append-only audit trail, and access by hospital.
* **Honest evaluation:** a paired simulation with intervals, reported even where the official order does not come first.

## 🧪 Running tests

```bash
dotnet test -c Release
```

190 tests: domain rules, 120 pools solved by brute force and compared under two policies, proof checking and tampering, the service with a real SQLite file, and the API end to end.

## 📚 Source

The priority order, scoring points and historical figures come from D. Manlove and G. O'Malley, *Paired and Altruistic Kidney Donation in the UK: Algorithms and Experimentation*, and [their 2013 slides](https://archive.illc.uva.nl/COST-IC1205/documents/Budapest-2013-Slides/Manlove-3.pdf). The scheme has changed since then.

## 📄 License

MIT. See [LICENSE](LICENSE).

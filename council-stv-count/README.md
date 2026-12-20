# 🗳 Council Election STV Count

Counts a Scottish council election from scanned ballot papers to a declared result. Scottish wards elect three or four councillors by **single transferable vote (STV)**: voters rank the candidates, and votes a winner does not need move on to the next choice at a reduced value. This service takes in batches of scanned papers, sends unclear ones to two people for a decision, runs the count to the letter of the rules in the Scottish Local Government Elections Order 2011, stops when the law says a lot must be drawn, has the result checked by a second, independent program, and then locks and publishes it.

The council, the wards and the voters are made up. This is not certified election software.

## 🏛 Architecture

```mermaid
flowchart LR
    S[Scanned batch] --> I[Batch intake<br/>whole or not at all]
    I --> M{Mark reader}
    M -- clear --> P[(Papers)]
    M -- doubtful --> A[Two adjudicators]
    A -- agree --> P
    A -- disagree --> R[Returning officer] --> P
    P --> C[Statutory count]
    C -- tie at every stage --> L[Lot drawn by a person] --> C
    C --> V{Independent<br/>verifier}
    V -- every stage agrees --> D[Declared, locked,<br/>published]
```

Rule-by-rule mapping, design decisions and limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (Microsoft.Data.Sqlite, embedded migrations, triggers), xUnit + `WebApplicationFactory`, Python cross-check

## 🧩 The problem

An election count must be right, must be seen to be right, and cannot be quietly corrected afterwards. The difficult parts:

* **Fractions of votes.** Transfer values are cut to five decimal places, "any remainder being ignored". Round instead of cutting, or use floating point, and totals drift until a close exclusion goes the other way.
* **Ties.** The law looks back to the most recent stage where the candidates were not level. If there is none, a person draws a lot. Software must not choose.
* **Unclear papers.** A cross instead of a 1, two 1s, a signature. A program should not throw away somebody's vote.
* **Human error in the hall.** A batch scanned twice, a paper stuck in the wrong bundle, a count started before the last box arrived.
* **Trust.** Candidates will ask for proof. "The computer says so" is not an answer.

## ✨ Features

* **Statutory count** as a pure function in whole 1/100,000ths of a vote. No floating point, no clock, no randomness.
* **Lots are drawn by people.** The count stops and names the tied candidates; the recorded draw is replayed on every recount and is void if any paper changes.
* **Independent verifier** that replays each published stage paper by paper, with different arithmetic, before a declaration is allowed. Tests hand it doctored records, including one that is off by 0.00001 of a vote.
* **Mark reader** with the five statutory rejection grounds. It proposes; it never rejects.
* **Two-person adjudication**: neither sees the other's answer, nobody rules twice, disagreements go to the returning officer.
* **Safe intake**: batch totals must match their header, resending a batch is harmless, a paper number can only be counted once, and the total cannot pass the number of papers verified.
* **Final means final**: database triggers refuse changes after the declaration, and a hash-chained audit log shows tampering even by somebody who removes them.
* **Public result** with every stage, and the anonymous papers as a `.blt` file that other STV programs can read.
* **Roles**: scanner, adjudicator, returning officer, public.
* **Experiments**: the statutory method against Meek's method and against plain first preferences, and how many misread papers it takes to change a result.

## 🚀 Quick start

```bash
dotnet build -c Release
# a whole count: scan 5,000 papers, adjudicate, count, declare
dotnet run -c Release --project src/StvCount.Cli -- night
# count a file (a lot, if one is needed, is given with --lot <candidate number>)
dotnet run -c Release --project src/StvCount.Cli -- count data/glenmarrow.blt
# the API, with the demo tokens from appsettings.Development.json
dotnet run --project src/StvCount.Api --environment Development --urls http://localhost:5187
curl -X POST localhost:5187/contests -H "Authorization: Bearer demo-returning-officer" \
  -H "Content-Type: application/json" \
  -d '{"council":"Strathlorne","ward":"Pier","seats":1,"verifiedPapers":2,"candidates":[{"name":"Ann"},{"name":"Bo"}]}'
```

Demo tokens: `demo-scanner`, `demo-adjudicator-1`, `demo-adjudicator-2`, `demo-returning-officer`. The API description is at `/openapi/v1.json`.

## 📟 Example output

From `stvcount night` (stages 3 to 7 left out here):

```text
Scanned 5,000 papers, 78 doubtful.
Adjudicated 78: 5 went to the returning officer, 57 rejected.

Strathlorne Council: Glenmarrow and Pier
4,943 valid papers, 4 seats, quota 989

Stage 1: first preferences
  Abernethy   Civic Alliance       1621.00000     +1621.00000  ELECTED
  Carnegie    Labour & Trades      1208.00000     +1208.00000  ELECTED
  Farquhar    Unionist Forum        949.00000      +949.00000
  Baillie     Liberal Reform        376.00000      +376.00000
  Galbraith   Civic Alliance        289.00000      +289.00000
  Drummond    Green Future          219.00000      +219.00000
  Haldane     Independent           184.00000      +184.00000
  Erskine     Labour & Trades        97.00000       +97.00000
  not transferable                    0.00000   lost to fractions 0.00000

Stage 2: surplus of Abernethy, 1,621 papers
  Carnegie    Labour & Trades      1208.00000
  Abernethy   Civic Alliance        989.00000      -632.00000
  Farquhar    Unionist Forum        949.00000
  Galbraith   Civic Alliance        723.32632      +434.32632
  Baillie     Liberal Reform        376.00000
  Drummond    Green Future          219.00000
  Haldane     Independent           184.00000
  Erskine     Labour & Trades        97.00000
  not transferable                  197.66916   lost to fractions 0.00452

...

Stage 8: last vacancies filled
  Abernethy   Civic Alliance        989.00000
  Carnegie    Labour & Trades       989.00000
  Farquhar    Unionist Forum        949.00000                  ELECTED
  Galbraith   Civic Alliance        854.28624                  ELECTED
  Baillie     Liberal Reform        487.61418
  not transferable                  674.09338   lost to fractions 0.00620

Elected: Abernethy, Carnegie, Farquhar, Galbraith
Rejected papers: MoreThanOneFirstPreference 11, NoFirstPreference 10, UnmarkedOrUncertain 17, VoterIdentifiable 19
Audit log: 184 entries, chain intact
```

Abernethy had 1,621 votes and needed 989. The surplus of 632 moves as all 1,621 papers at 632 / 1,621 = 0.38988 of a vote each, and cutting at five places loses 0.00452 of a vote.

## 📊 What the experiments show

**The method matters as well as the votes.** 1,000 synthetic wards of 4,000 voters (`stvcount compare`):

| Counted another way | Wards electing different people |
|---|---|
| Meek's method (recalculates with a falling quota) | 196 (19.6%) |
| First preferences only | 326 (32.6%) |

The Meek figure is high because these synthetic voters often stop after one or two choices, and the two methods treat papers that run out differently. It looked suspicious, so `tools/cross_check.py` implements both methods again in Python: on 60 wards it gives the same 11 differences, and the same councillors in all 58 wards that needed no lot.

**Few wards are fragile.** 100 wards, each rescanned 20 times with neighbouring preferences swapped on some papers (`stvcount sensitivity`):

| Papers misread | Results changed | Wards that ever changed |
|---|---|---|
| 0.05% | 0.00% | 0 of 100 |
| 0.10% | 0.05% | 1 of 100 |
| 0.50% | 0.70% | 4 of 100 |
| 1.00% | 1.70% | 5 of 100 |
| 5.00% | 3.80% | 7 of 100 |

**Speed** (`stvcount bench`, Apple silicon laptop, 10 candidates, 4 seats):

| Papers | Distinct rankings | Merge | Count | Independent check |
|---|---|---|---|---|
| 10,000 | 1,289 | 14 ms | 0.34 ms | 18 ms |
| 100,000 | 4,908 | 44 ms | 0.29 ms | 58 ms |
| 500,000 | 10,164 | 94 ms | 0.28 ms | 150 ms |

## 🏗 Project structure

```text
src/StvCount.Domain/        VoteValue, MarkReader, StatutoryCounter, TieBreaker, CountVerifier, AlternativeCounts
src/StvCount.Application/   Contests, BatchIntake, Adjudication, Counting, AuditLog, BltFile, WardSimulator
  Persistence/Migrations/   SQL schema with constraints and triggers
src/StvCount.Api/           minimal API, bearer-token roles, problem details
src/StvCount.Cli/           count, generate, night, compare, sensitivity, bench
tests/StvCount.Tests/       worked examples, properties, doctored records, services on real SQLite, HTTP
tools/cross_check.py        the same count in Python with exact fractions
data/glenmarrow.blt         a sample ward
```

## 🎯 Skills demonstrated

* Turning legislation into code that can be traced rule by rule, and writing down where the text is silent
* Pure domain model with exact integer arithmetic, separated from storage and HTTP
* Verification by an independent checker, property tests and a second implementation in another language
* Concurrency-safe, idempotent writes with database constraints as the last line of defence
* Audit trail, separation of duties and role-based access
* Questioning a surprising result before publishing it

## 🧪 Running tests

```bash
dotnet test -c Release   # 147 tests
```

They cover hand-worked transfers, ties and lots; 80 generated elections checked for seat count, vote conservation and proportionality to solid coalitions; tampered records; twelve scanners sending one batch at once; and a full count over HTTP.

## 📄 License

MIT. See [LICENSE](LICENSE).

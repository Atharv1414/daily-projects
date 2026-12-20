# Architecture

```mermaid
flowchart TB
    subgraph Hall[Counting hall]
        SC[Scanner] --> B[Batches]
        AD[Two adjudicators] --> R[Rulings]
        RO[Returning officer] --> L[Lots, declaration]
    end
    B & R & L --> API[StvCount.Api<br/>bearer tokens, three roles]
    API --> APP[StvCount.Application<br/>BatchIntake · Adjudication · Counting · AuditLog]
    APP --> DB[(SQLite<br/>papers, rulings, runs, hash chain)]
    APP --> DOM[StvCount.Domain<br/>pure functions, no packages]
    DOM --> MR[MarkReader]
    DOM --> SCN[StatutoryCounter]
    DOM --> V[CountVerifier]
    CLI[StvCount.Cli<br/>count, night, compare, sensitivity, bench] --> APP
    PUB[Public] -- "/results" --> API
```

| Project | Holds | Depends on |
|---|---|---|
| `StvCount.Domain` | The rules: reading marks, the count, look-back, the verifier, Meek's method | nothing |
| `StvCount.Application` | Intake, adjudication, runs, audit, `.blt` files, the ward simulator | Domain, SQLite |
| `StvCount.Api` | Endpoints, roles, problem details | Application |
| `StvCount.Cli` | Command line and experiments | Application |

## The path of a count

1. The returning officer creates a contest with the **verified number of papers** (from the ballot paper accounts).
2. Scanners send batches. A batch whose paper count differs from its header is refused whole.
3. `MarkReader` either reads a ranking or marks the paper doubtful. It never rejects a paper.
4. Two adjudicators rule without seeing each other's answer. Agreement settles the paper; disagreement sends it to the returning officer.
5. Counting starts only when received = verified and nothing is doubtful.
6. If the rules call for a lot, the run stops and names the tied candidates. The officer draws, records the result, and the count runs again from the start with it.
7. The declaration reloads the papers, checks their fingerprint against the run, has `CountVerifier` test every stage, then locks the contest.

## Which rules are implemented

The source is Schedule 1 of the Scottish Local Government Elections Order 2011 (SSI 2011/399), **as originally made**. Later amendments were not checked.

| Rule | Where |
|---|---|
| 44(1) grounds for rejection | `RejectionGround`, `MarkReader` |
| 45 the returning officer's decision is final | `Adjudication` |
| 46, 47, 48 first stage, quota, election at the quota | `StatutoryCounter` |
| 49 transfer value to five places, remainder ignored | `VoteValue.TransferValue` |
| 50 largest surplus first; ties by most recent unequal stage, then lot | `TieBreaker` |
| 51, 52 exclusion and its ties | `StatutoryCounter`, `TieBreaker` |
| 53 last vacancies, no further transfer | `StatutoryCounter.FillLastVacancies` |

Where the Schedule is silent, the project makes a choice:

* **A break in the sequence** (1, 2, 4 or 1, 2, 3, 3). The paper counts up to the break. The Schedule only deals with the first preference.
* **Three or more tied, and the first unequal stage leaves two level.** The look-back goes on with those two. Drawing a lot at once would also be a fair reading.
* **Order of candidates elected at the same stage.** Listed by votes. This is presentation; the order of surplus transfers follows rule 50.

## Decisions and trade-offs

**Integers of 1/100,000 of a vote, not `decimal` or `double`.** The rule truncates at five places, so this representation is exact. `decimal` would also work but leaves truncation to every call site. `double` would be wrong: a tie decided by the fifteenth digit is still a wrong result. The product inside the transfer value needs up to 57 bits for a ward and more for large tests, so it is taken in `Int128`.

**Identical rankings are merged before counting.** Under this method every paper with the same ranking is always in the same pile at the same value, so a ranking needs one holder, one depth and one value. 500,000 papers become about 10,000 rankings and a count takes 0.3 ms. The cost is that the merge takes longer than the count. The alternative, real piles of papers, is simpler to relate to the hall, and the verifier does exactly that.

**The counter never draws a lot.** It is a pure function of (papers, seats, lots drawn). A random number generator inside it would make two runs of the same papers differ and would hide from the candidates that chance decided a seat. A stopped run and a replay cost microseconds, so there is no need to save a half-finished count.

**A lot belongs to a fingerprint of the papers.** If a paper changes after the draw, the tie may no longer exist, so the old draw is not used.

**A verifier that shares no arithmetic with the counter.** `CountVerifier` follows the published stages, moves papers one at a time in `decimal`, and asks at each stage: was this the largest surplus, did this candidate have the fewest votes, does every vote add up? Checking a record is easier than producing one, so the checker is easier to trust. It does not check that a look-back or a lot was resolved correctly, only that the record says how. The rejected alternative was running the same counter twice, which repeats the same bug. For a third opinion, `tools/cross_check.py` recounts `.blt` files in Python with exact fractions.

**The machine proposes, people decide.** Even a blank paper goes to adjudication. This costs time (about 1.5% of papers in the simulation), but a rejected paper is a lost vote, and rule 44 leaves the decision to the returning officer.

**Rules in the database as well as the code.** The primary key on (contest, paper number) stops double scanning even if two scanners race. Triggers refuse changes to audit entries, runs, and papers after the declaration. `BEGIN IMMEDIATE` takes the write lock before any check, so "read, decide, write" is safe between processes.

**A hash chain in the audit log.** Each entry holds the hash of the one before. Triggers stop accidents; the chain shows tampering by somebody who can drop triggers. It does not stop a person who rewrites the whole chain. That would need the last hash to be published or signed outside the system, and the papers' fingerprint in the public result is a step towards that.

**SQLite.** One hall, one server, a few scanners writing batches: one writer at a time is enough. A national system with many halls would need a server database, and the SQL here would need little change.

**Runs are stored as JSON.** A count record is written once, read whole and never queried by stage. Stage tables would add joins and no benefit.

## Limits

* One contest is counted at a time per request. There is no progress reporting because none is needed at this speed.
* By-elections with one seat work (the method becomes the alternative vote), but the manual-count variation in rule 55 is not implemented.
* Tokens are static and configured as hashes. A real system would use the council's identity provider and hardware keys.
* Optical character recognition is not included. The input is what a scanner reports.
* The simulated voters are invented. The comparison numbers say something about the methods, and nothing about a real ward.

## Next steps

* Sign the declared result and publish the last audit hash.
* Count all wards of a council from one queue.
* Risk-limiting audit: how many physical papers to pull by hand to confirm a result.

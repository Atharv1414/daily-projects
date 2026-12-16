# 🖋 Contract Redline Server: Live Co-Drafting Without Lost Edits

Two law firms edit one contract at the same time, online or on a train with no signal, and every copy ends up with the same redline. The text is a **sequence CRDT written from scratch** (Fugue), with tracked changes built into its state. Agreed wording changes only when the other side accepts, and accepting covers only the words the reviewer had on screen.

## 🏛 Architecture

```mermaid
flowchart LR
    B[Buyer's editor<br/>DraftSession + outbox] <-- "SignalR: join, submit, ops" --> H[NegotiationHub]
    S[Seller's editor<br/>DraftSession + outbox] <--> H
    R[HTTP clients] -- "decisions, versions, audit" --> E[Minimal API]
    H --> M[MatterService<br/>one lock per contract]
    E --> M
    M --> G{Gatekeeper<br/>who may propose,<br/>who may agree}
    G -- allowed --> D[ContractDocument<br/>Fugue tree + treap index]
    M -- "hash-chained, append-only" --> L[(SQLite<br/>operation log)]
    D --> V[Redline, agreed text,<br/>version compare, contract checks]
```

The design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SignalR, JWT, SQLite, xUnit + `WebApplicationFactory`

## 🧩 The problem

Contracts are negotiated by emailing Word files back and forth. Each side waits for the other, two people's edits have to be merged by hand, and things go wrong quietly:

* somebody accepts a change, not knowing that a sentence was added to it a minute earlier
* a clause is deleted while another clause still refers to it
* nobody can show exactly who agreed to which words, and when

Ordinary live editors merge the typing but have no idea that the two sides are opponents. Here the rules of a negotiation are part of the merge.

## ✨ Features

* **Offline-first editing.** Edits apply locally at once and queue up. On reconnecting, a version vector tells the server exactly what is missing.
* **No interleaving.** When two people type in the same place, their words stay whole, even if typed backwards.
* **Tracked changes that merge.** A replacement is one change, so it can't be half accepted. Two colleagues who decide differently at the same time create a visible **dispute**, not a silent winner.
* **You accept only what you saw.** A decision names the last keystroke it covers. Words added to the change later, or at the same moment, stay undecided.
* **Agreed text is protected.** Taking back your own proposal makes it vanish. If the other side had already accepted it, the withdrawal becomes a proposal to delete.
* **A gatekeeper** checks every operation before it is stored: signature, side, role, gaps, malformed text. Nobody can accept their own change or write as someone else.
* **Contract checks** warn about broken clause references and lost definitions that the open changes would cause.
* **Issued versions** can be re-read exactly as they stood, and any two can be compared word by word (Myers diff).
* **Audit trail.** The log is append-only and hash-chained. `/audit/verify` names the first altered entry.

## 🚀 Quick start

```bash
dotnet run --project src/Redline.Sim -c Release -- demo       # a short negotiation in the terminal
dotnet run --project src/Redline.Sim -c Release -- converge   # 200 negotiations over a bad network
dotnet run --project src/Redline.Sim -c Release -- bench
dotnet run --project src/Redline.Server                       # http://localhost:5080, OpenAPI at /openapi/v1.json
```

In Development, `POST /dev/token {"user":"amira"}` gives you a token. Outside Development that endpoint doesn't exist, and the server won't start without a `Redline__SigningKey` of at least 32 bytes.

## 📟 Example output

From `demo`. Both sides edited offline, then reconnected:

```text
[-1. "Term" means the period of 24 months from the date of this agreement.
-]2. The Supplier shall deliver the Goods within [-30 days-][+14 days+] of each order.
3. Either party may end this agreement during the Term by giving [-60 days' notice-][+90 days' notice+].
4. The Supplier's total liability is limited to [-£100,000-][+£500,000+], subject to clause 5.[-
5. Nothing in this agreement limits liability for fraud.-]

Copies identical: True

Knock-on problems if every open change were accepted:
  BrokenReference: The text refers to clause 5, which does not exist.
  LostDefinition: "Term" is still used (1 place) but its definition would go.
```

Then the Seller accepts "14 days" while the Buyer, offline, adds to the same change. Only the words the Seller had seen are agreed:

```text
2. The Supplier shall deliver the Goods within 14 days[+ (time being of the essence)+] of each order.
```

From `converge`, where messages are delayed, repeated and reordered. Every result is also checked against a second, much simpler implementation:

```text
200 negotiations, 5 people each, 50,645 operations, 222,120 deliveries
11,565 duplicates ignored, up to 139 operations held back waiting for an earlier one
200 of 200 ended with identical copies that also match the reference (1.5 s)
```

From `bench` on an Apple M2, with 100,013 operations on a 314,000-character contract:

| Measure | This design | One node per character |
|---|---:|---:|
| Local edit, median / 99th percentile | 0.5 / 20 µs | not timed |
| Reload from the whole log | 121 ms | 141 ms |
| Find one position in the text | part of the edit above | 202 ms |

The index makes editing fast. It barely helps reloading, which is why there are no snapshots: see the architecture notes.

## 🏗 Project structure

```text
src/Redline.Core/Crdt/      ids, operations, Fugue tree, treap index, change decisions, editor session
src/Redline.Core/Review/    gatekeeper rules, word diff, contract checks, renderer
src/Redline.Server/         minimal API, SignalR hub, tokens, service layer, SQLite log and migrations
src/Redline.Sim/            demo, bad-network simulation, benchmark, reference implementation
tests/Redline.Tests/        67 tests: CRDT, rules, diff, HTTP, live SignalR clients
```

## 🎯 Skills demonstrated

* Distributed systems: a CRDT with causal delivery, version vectors, idempotent sync and multi-value decisions
* Data structures from scratch: an order-statistic treap over run-length-encoded text
* Testing concurrent code: randomised simulation checked against an independent implementation
* API design: minimal APIs, SignalR, JWT, per-contract access control, problem details, OpenAPI
* Reliability: all-or-nothing batches, recovery when a write fails, tamper-evident audit log

## 🧪 Running tests

```bash
dotnet test -c Release
```

67 tests. They include live SignalR editors that drop out and catch up, a write that fails halfway, a tampered log and 17 kinds of refused operation.

## 📄 License

MIT. The contract text and the firms are invented, and nothing here is legal advice.

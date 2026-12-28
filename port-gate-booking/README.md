# ⚓ Port Gate Booking

A container port gives each lorry a one-hour slot at the gate. If the booking system stops, the lorries keep coming and nobody knows who is expected. This one runs on three servers and keeps going when any one of them dies: in tests on a laptop, bookings stopped for about 0.4 seconds, nothing confirmed was lost and no slot was sold twice.

The servers agree with each other using Raft, written from scratch in C#. To find out whether I got it right, I built a simulator that runs the real code through crashes, torn disk writes and broken networks: **50,000 runs, 278,321 crashes, 2 million checked requests, no broken promises**. Then I planted eight classic mistakes one at a time to make sure the simulator would notice. It found all eight. Saltreach Container Terminal is fictional.

## 🏛 Architecture

```mermaid
flowchart LR
    H[Haulier] -- book, with a<br/>repeat-safe key --> F[Any server]
    F -- points to --> L
    subgraph Cluster
      L[Leader] -- copy of every change --> A[Follower]
      L --> B[Follower]
      A -- saved to disk --> L
      B -- saved to disk --> L
    end
    L --> G[Gate book<br/>same rules, same order,<br/>same result everywhere]
    S[Simulator:<br/>fake clock, network, disks] -. runs the same code .-> Cluster
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, `System.Threading.Channels`, `BackgroundService`, xUnit, Docker Compose

## 🧩 The problem

1. **One server is one failure away from a closed gate.** Two servers are worse: when they lose sight of each other, both think they are in charge and both sell the last place.
2. **"Did my booking go through?"** A reply can get lost after the booking was made. The driver's office tries again, and now holds two slots.
3. **Bugs in this kind of code hide.** They need a crash at the wrong moment, then a second one. Ordinary tests pass for months.

## ✨ Features

**Agreement between servers**
- A booking is confirmed only when two of the three servers have it on disk.
- Views are never out of date. A leader checks that it still is the leader before it answers, which costs a message and no disk write.
- A server that reconnects after a bad cable cannot disturb a healthy leader (trial votes).
- Leadership can be handed over before a planned restart.
- Old history is folded into snapshots, and a server that was away too long is sent one.

**Gate rules**
- Moving a booking takes the new place or keeps the old one.
- A repeated request gets its first answer, even from a different server after a crash.
- No haulier can take more than its share of an hour. Late cancellations and missed slots are charged.
- Container numbers are checked with their check digit (ISO 6346).
- Rules and the time travel with each change, so three servers with three clocks still decide the same.

**Finding out if it works**
- A whole cluster in one thread, driven by one number. The same seed gives the same run, so every failure can be replayed.
- A checker that looks at what clients were told and searches for any order of events that explains it.

## 🚀 Quick start

```bash
make demo        # three servers, one killed while lorries are being booked
make simulate    # 5,000 runs of trouble, about 5 seconds
make bugs        # plant each mistake and find it, about half a minute
```

Three separate servers with Docker:

```bash
docker compose up --build
curl -L -X PUT localhost:5301/slots/2027-06-01T09:00:00Z -H "X-Api-Key: demo-planner" \
  -H "Content-Type: application/json" -d '{"lorries": 40}'
curl "localhost:5301/health"
```

The Docker addresses (`gate1`, `gate2`) are only known inside the network, so from outside send requests to the leader named by `/health`. The API description is at `/openapi/v1.json`.

## 📟 Example output

`quayside demo` starts real servers that talk over real sockets:

```text
Three servers are up and server 1 leads. Tomorrow 09:00 has room for 20 lorries.
   53 ms  server 1 is switched off while bookings are arriving
  482 ms  server 2 has taken over
  690 ms  30 lorries asked: 20 booked, 10 told the hour is full
  774 ms  server 1 is back and has caught up
          server 1  Follower  entry 34  book b384bc80528f72e4
          server 2  Leader    entry 34  book b384bc80528f72e4
          server 3  Follower  entry 34  book b384bc80528f72e4
```

`quayside bugs` puts one mistake at a time into the code:

| Planted mistake | Found in run | How it showed |
|---|---|---|
| Confirms before saving to disk | 1 | servers never stop arguing about lost entries |
| A late message shortens the log | 1 | the same |
| Ignores repeat-safe keys | 1 | an answer nothing can explain |
| Snapshot leaves the keys out | 2 | an answer nothing can explain |
| Leader answers views without checking | 4 | a view from the past |
| Votes for a server with a shorter log | 5 | a confirmed booking disappears |
| Forgets its vote after a restart | 1,824 | two leaders at once |
| Counts copies of old entries as confirmed | 28,362 | a confirmed booking disappears |

The last one is the well-known trap in figure 8 of the Raft paper. My first version of the simulator missed it, and missed the forgotten vote too. Both appeared only after I made the network slower, sent entries one at a time and switched new leaders off in their first moments. Without the planted mistakes I would have trusted a test that could not see them.

## ⏱ Speed

`quayside bench 5000` on an Apple M2, with all three servers and the clients sharing one laptop and one disk:

| | Per second | Median | 99th percentile |
|---|---|---|---|
| Book, one at a time | 127 | 7.8 ms | 12.1 ms |
| Book, 128 at once | 4,700 | 26.6 ms | 73.2 ms |
| View slots, one at a time | 2,602 | 0.4 ms | 0.5 ms |
| View slots, 128 at once | 46,590 | 1.7 ms | 14.0 ms |

A booking waits for two disk flushes. When many arrive together they share those flushes, which is why 128 clients get 37 times the bookings of one. Killing the leader 20 times stopped bookings for 409 ms (median) and 552 ms at worst.

## 🏗 Project structure

```text
src/Quayside.Raft/        the algorithm, its disk format and the replica that joins them
src/Quayside.Gate/        slots, bookings, fees. No clock, disk or network
src/Quayside.Simulation/  fake network, disks and clients; the checker; the bug hunt
src/Quayside.Server/      HTTP API, links between servers, API keys
src/Quayside.Cli/         demo, simulator, benchmark
tests/Quayside.Tests/
```

## 🎯 Skills demonstrated

- **Distributed systems**: leader election, log replication, linearisable reads, snapshots, leadership transfer
- **Testing what is hard to test**: deterministic simulation, fault injection, history checking, planted bugs
- **Durability**: append-only log with checksums, recovery from torn writes, refusal to start on real damage
- **API design**: repeat-safe requests, honest "I don't know" answers (504), redirects to the leader, paging, roles
- **Concurrency without locks**: one loop owns the state, with batched disk flushes and bounded queues

## 🧪 Running tests

```bash
dotnet test
```

100 tests in about 15 seconds: the algorithm, recovery, gate rules, the checker, 1,500 simulated runs, seven planted mistakes, and real servers over HTTP. The eighth mistake needs 28,362 runs, so it is left to `make bugs`.

## 📄 License

MIT

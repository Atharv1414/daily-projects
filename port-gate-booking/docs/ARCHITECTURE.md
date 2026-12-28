# Architecture

## One request

```mermaid
sequenceDiagram
    participant C as Haulier
    participant L as Leader
    participant F as Followers
    C->>L: POST /bookings, Idempotency-Key: k1
    Note over L: stamp the time, add to the log
    L->>L: flush to disk
    L->>F: entry 34
    F->>F: flush to disk
    F-->>L: have 34
    Note over L: two of three have it: confirmed
    L->>L: apply entry 34 to the gate book
    L-->>C: 200, booking 12
    L->>F: 34 is confirmed (with the next message)
```

## Layers

| Project | Knows about | Does not know about |
|---|---|---|
| `Raft/RaftNode` | terms, votes, the log | time, threads, disk, network |
| `Raft/RaftStore` | file format, recovery | what the entries mean |
| `Raft/Replica` | the order "save, send, apply, answer" | HTTP, bookings |
| `Gate/GateBook` | every rule about lorries | that there is more than one server |
| `Server` | HTTP, keys, timers, queues | how agreement works |
| `Simulation` | everything, because it plays the part of the world | |

`RaftNode` takes a message or a tick and returns a list of work. That is the decision the rest depends on: the simulator and the service run exactly the same `Replica`, `RaftStore` and `GateBook`, and differ only in who delivers the messages.

## Decisions

**Raft, not a database with a standby.** A managed database would be the sensible choice in most companies. It moves the question of who takes over, and what was confirmed, into a product. The aim here was to answer it, and a gate book is small enough to keep in memory. I chose Raft over Paxos because its rules are easier to check one by one.

**Confirmed means on two disks.** Answering from memory would be much faster for a single client. It would also lose bookings in a power cut that takes out the whole cabinet.

**Views ask first.** Three options:

| | Cost | Risk |
|---|---|---|
| Put every view through the log | a disk flush for each | none |
| Trust a time-limited lease | nothing | wrong if a clock runs slow |
| **Confirm leadership with one message round** | a whole view takes 0.4 ms here | none |

**The time is part of the command.** If each server looked at its own clock, one would accept a booking at 08:59:59 and another would refuse it, and the copies would differ for good. The leader stamps the time once, and the book never lets time go backwards when a new leader's clock is behind. Rules such as fees go through the log for the same reason.

**Repeat-safe keys live in the replicated book.** If they were kept beside it, a retry would reach a new leader that had never seen the key. They are kept for 24 hours of the book's own time, and refusals are remembered as well as successes.

**An honest third answer.** When leadership moves while a booking is in flight, the server does not know what became of it. It answers 504 and says so. Repeating the request with the same key settles it.

**Damage is treated differently from a crash.** A broken last record is what a power cut leaves, and nobody was told about it, so it is removed. A broken record with good ones after it is a failing disk. That server may have voted or confirmed something it no longer remembers, so it refuses to start.

**Dropping messages between servers is fine.** Each link has a short queue that throws away its oldest message when full. Raft repeats itself, and a dead server must not hold up the others.

## The simulator

One seed chooses the number of servers (three or five), how bad the network is, how long outages last, how often snapshots are taken and what clients ask for. Time is a number in a priority queue. A run covers 10 to 20 seconds of cluster time, and eight cores finish nearly a thousand runs a second.

What it does to the cluster: loses, delays and repeats messages; cuts servers off, sometimes in one direction only; switches them off, including halfway through a disk write and during recovery; hands leadership over at bad moments; runs clocks up to 10% fast or slow.

What it checks:

1. Never two leaders in one term.
2. A new leader has everything confirmed in earlier terms.
3. Every server applies the same entry at the same place.
4. No slot is over its limit on any server, at any moment.
5. When the trouble stops, everybody ends with the same book.
6. Some order of the requests explains every answer the clients got (linearisability, by the Wing and Gong search with remembered dead ends).

**A false alarm worth keeping.** With harsher faults, check 2 failed on the unmodified code in 2 of 10,000 runs. A server had won term 8 from votes that arrived late, while another already led term 9 and had confirmed newer entries. That is allowed: nobody follows the late winner. The check claimed more than Raft promises, and now it compares only with earlier terms.

**Planted mistakes** are switched on through an `internal` setting that only the simulator and the tests can reach. A few `if` statements in the real code are the price. The alternative, a modified copy of the code, would drift away from it.

**What it cannot show.** It explores the faults I thought of. It does not prove anything, it does not run the HTTP layer (the server tests do that), and its disks tear the end of a write but never reorder it.

## Known limits

- **The list of servers is fixed.** Replacing one for good means stopping the cluster. Raft has a procedure for changing members while running, and it is the first thing I would add.
- **The book must fit in memory,** and a snapshot is written on the same loop that answers requests. With 14 days of bookings that is a short pause. A much larger book would need to be written in the background.
- **A server with a failed disk cannot simply be wiped and restarted,** because it would forget its votes. It needs the membership change above.
- **All requests go to the leader.** Followers could share the views by asking the leader only for its position.
- **Traffic between servers is plain HTTP with a shared key.** Between buildings it needs TLS.
- **Keys for hauliers are in the settings.** A real port would connect an identity provider.
- **Speeds were measured on one laptop.** Three machines would have three disks but a real network between them.

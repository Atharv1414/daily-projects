# Architecture

## The parts

```mermaid
flowchart TB
    subgraph Core["Redline.Core (no I/O, no packages)"]
        Op[Op: insert, delete, decide] --> Doc[ContractDocument]
        Doc --> Tree[Fugue tree of runs<br/>defines the order]
        Doc --> Treap[OrderIndex treap<br/>position to run and back]
        Doc --> Ch[Change<br/>multi-value decisions]
        Gate[Gatekeeper] --> Doc
        Session[DraftSession<br/>positions to operations] --> Doc
    end
    subgraph Server[Redline.Server]
        Service[MatterService] --> Gate
        Service --> Store[(MatterStore<br/>hash-chained log)]
        Hub[NegotiationHub] --> Service
        Http[Endpoints] --> Service
    end
    Sim[Redline.Sim] --> Session
    Sim --> Ref[ReferenceDocument]
```

### One submitted batch

```mermaid
sequenceDiagram
    participant C as Client
    participant S as MatterService
    participant D as SQLite
    participant O as Other clients
    C->>S: Submit(ops)
    Note over S: take the contract's lock
    loop each operation
        S->>S: already stored? same content: skip, different: refuse
        S->>S: Gatekeeper.Check, then apply in memory
    end
    S->>D: append all accepted ones in one transaction
    S->>O: broadcast, still inside the lock
    S-->>C: confirmed through N, refusal if any
```

If the write fails, memory is ahead of the disk. The in-memory copy is dropped and the next request rebuilds it from the log.

## Key decisions

### Fugue, not RGA, YATA or operational transformation
Operational transformation needs a transform for every pair of operation types and a server to order them. With tracked changes and decisions that becomes a large table that is hard to get right. Among CRDTs, RGA is the simplest, but it can shuffle two people's letters together when they type backwards at the same spot. Fugue doesn't, and its definition is short: every character hangs from a parent, on the left or the right, and the text is the in-order walk of that tree. Two copies with the same nodes must have the same text, which makes convergence easy to argue and to test.

### Runs in two trees
One node per character is wasteful when people type in bursts. A `Run` holds consecutive characters and is split only when something attaches to its middle or changes the state of part of it. Each run sits in the Fugue tree, which defines the order, and in a treap, which finds a position in O(log n). Keeping both in step is the trickiest code here, so `ReferenceDocument` implements the same CRDT with neither, and the randomised tests compare the two character by character, tombstones included.

### State is worked out, never stored as an event
Whether text is agreed, proposed, struck, contested or gone is a pure function of the operations held. That is what makes the result independent of arrival order.

| Insertion | Deletions on it | Shown as |
|---|---|---|
| agreed | none open | plain text |
| agreed | open | struck |
| proposed | open, by the same side | gone (withdrawn) |
| proposed | open, by the other side | contested |
| rejected | any | gone |
| any | one accepted | gone |

### Decisions carry what the reviewer saw
A decision on a change "as a whole" is unsafe, because the author may be typing into it at that moment. So a decision says `Through`, the last counter of the change that was on screen. Runs are split at that point. HTTP clients have to send it too, in the same spirit as an `If-Match` header.

### Disputes are kept
Last-writer-wins would let one colleague's click silently override another's. Decisions form a multi-value register: each lists the ones it replaces, and any left over that disagree make the change `Disputed`, which counts as undecided. Either colleague can settle it.

### The server is an authority, not only a relay
A CRDT merges whatever it is given, including a forged acceptance. The gatekeeper therefore checks operations against the document as it stands. The cost is that a client whose operation is refused has diverged: it must drop its copy and rebuild. Honest clients meet this only if their access changes while they are offline.

### No snapshots
The usual advice is to snapshot so that loading doesn't replay the log. Measured, 100,013 operations replay in 121 ms, not counting the database read and JSON parsing. A snapshot format would be a second description of the state to keep compatible for years, so it isn't worth it at this size.

### Hash chain
Each log entry's hash covers the previous hash. SQLite triggers block updates and deletes, and the chain shows it if someone removes the triggers. It does not stop a person with full database access from rewriting the whole chain. Sending the latest hash to both firms with each issued version would close that gap.

## Known limitations

* One server process owns each contract, because the lock is in memory. Running several would need routing by contract id, or a lock in the database.
* Contracts stay in memory once opened. There is no eviction.
* Tombstones are never removed, as the log is the legal record. The text buffer only grows.
* Plain text only: no tables, styles or automatic numbering. Reading and writing `.docx` would be the first thing a real firm asked for.
* A device has to keep its queue. Two tabs sharing one device name could create different operations with the same id. The server refuses the second one, but that tab loses its edit.
* The contract checks use patterns, not a parser. They know "clause 7.3" and `"Term" means`, not schedules or cross-document references.
* Word compare treats more than 2,000 separate edits as one replacement.

## Next steps

* Let an approver delegate decisions for a time, recorded in the log.
* Comments anchored to character ids, so they survive edits around them.
* A browser editor that uses the same operations.

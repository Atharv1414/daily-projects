# Architecture

## Components

```mermaid
flowchart TB
    subgraph Control plane - single writer thread
        S[update_stream<br/>parse / format] --> RT[Router<br/>batch clock, damping scans]
        RT --> RIB[Rib]
        RIB --> POL[policy<br/>check_import]
        RIB --> DMP[FlapDamper]
        RIB --> BP[best_path<br/>select_best]
        RIB --> NH[NextHopTable<br/>Addr to uint16]
        RIB --> CB[pending changes<br/>map prefix to old/new]
        RT -->|drain every batch| FIB
    end
    subgraph FIB
        TR[BinaryTrie<br/>authoritative]
        A[DIR-24-8 copy]
        B[DIR-24-8 copy]
    end
    subgraph Data plane - many reader threads
        V[Fib::View<br/>shared_ptr to one copy] --> LK[lookup: 1-2 reads]
    end
    A -. published .-> V
    B -. spare .-> FIB
    TR --> POP[Poptrie::build<br/>compact alternative]
```

| Layer | Files | Responsibility |
|---|---|---|
| Domain | `ipv4`, `route`, `result` | Addresses, prefixes, peers, attributes and errors as values |
| Rules | `policy`, `best_path`, `damping` | Pure decision logic with no I/O, unit-tested in isolation |
| State | `rib` | All candidate paths, best path, coalesced FIB changes |
| Forwarding | `binary_trie`, `dir24_8`, `poptrie`, `fib` | Longest-prefix match and safe publication |
| Orchestration | `router` | Event replay, batching, damping release |
| Interfaces | `update_stream`, `apps/main.cpp` | Text feed, CLI, benchmarks |
| Test data | `generator` | Deterministic, portable scenario |

## Key design decisions

### 1. Deterministic MED instead of plain pairwise comparison
RFC 4271 compares MED only between routes from the same neighbouring AS, which makes "is better than" non-transitive. With three routes A, B (same AS) and C, you can get B > A, C > B and A > C, so a left-to-right scan picks a different winner depending on arrival order. Order-dependent routing causes persistent oscillation between routers. `select_best` groups candidates by neighbour AS, picks the best of each group *with* MED, then compares the group winners *without* it. `BestPath.NaiveSelectionDependsOnArrivalOrder` and `BestPath.DeterministicMedIsOrderIndependent` show the problem and the fix on the same three routes.

*Rejected:* `always-compare-med` (simple, but wrong when neighbours use MED on different scales) and ignoring MED altogether (customers use it for inbound traffic engineering).

### 2. DIR-24-8 with per-entry prefix length, updated in place
A plain DIR-24-8 only stores next hops, so deleting a prefix needs to know which covering route takes the entries back, which usually means a full rebuild of 16M entries. Storing the writer's prefix length (6 bits) in each 32-bit entry makes updates local:

- **insert P/len:** overwrite entries in P's range whose stored length is <= len, so more-specifics survive;
- **delete P/len:** entries whose stored length == len were written by P, so they get the covering route from the trie (one `longest_match(addr, len - 1)`).

Second-level groups are created when the first /25+ arrives and collapsed when 256 entries become identical again. The cost is one trie lookup per delete and a 32-bit rather than 16-bit entry (64 MB rather than 32 MB). Measured: p50 batch 0.7 µs, compared with 43 ms for a full build.

### 3. Left-right publication instead of RCU, a lock or copy-on-write
Readers must never block and must never see a half-applied batch.

| Option | Why not |
|---|---|
| Reader-writer lock | Every packet thread touches the lock's cache line, and writers stall forwarding. |
| Copy-on-write snapshot per batch | Copying 64 MB every 50 ms is 1.3 GB/s of memory traffic for a 3-prefix change. |
| Epoch-based RCU | Correct and fastest for readers, but it needs per-thread epochs and a grace-period detector. Too much machinery for this size. |
| **Left-right (chosen)** | Two copies. The writer patches the spare copy, swaps the pointer, waits until the old copy's `shared_ptr` count falls to one, then replays the same batch onto it. Memory is 2 x 64 MB. |

Readers take a `Fib::View` (one mutex-protected `shared_ptr` copy) per *batch of lookups*, not per packet. In the benchmark that gives 1.4 billion lookups/s on 4 threads. The writer's wait is bounded by the longest-held view, so the contract is "do not hold a view across a blocking call". `Fib.AHeldViewKeepsItsVersion` pins this behaviour down.

Batch order inside a replay is safe because the RIB coalesces to one change per prefix per batch, and the trie is moved to the batch's end state *before* either copy is patched. Every delete therefore sees the final covering route. `Fib.BothCopiesConvergeToAFullRebuild` checks this on random batches.

### 4. Change coalescing in the RIB rather than in the FIB
The RIB records `(prefix -> original old next hop, latest new next hop)` and drops entries whose old and new next hops are equal at drain time. That makes the FIB idempotent with respect to churn inside a batch. The trade-off between batch interval and write volume is in the README: 4.4% fewer FIB changes at 50 ms and 7.9% at 1 s. The batch interval is a convergence-time decision, so it is a config value, not a constant.

### 5. Poptrie kept as a rebuilt-on-demand structure
Poptrie is 12 times smaller than DIR-24-8 and as fast on random addresses, but incremental Poptrie updates (replacing subtrees and garbage-collecting the node and leaf arrays) are far more complex. A full build takes 53 ms for 200k routes, which is fine for a periodic snapshot (for example, exporting the FIB to a line card with little memory) but not for every 50 ms batch. The live FIB therefore uses DIR-24-8.

### 6. Portable deterministic data generation
`std::uniform_int_distribution` produces different sequences on libstdc++ (Linux CI) and libc++ (macOS). The generator uses `mt19937_64` (specified by the standard) with its own `below()` and `unit()` helpers, so a seed means the same scenario everywhere.

### 7. Errors as values at the edges, exceptions only for broken invariants
Parsing returns `Result<T>`. A corrupt feed line is counted and skipped. Running out of DIR-24-8 groups or next-hop indices throws, because carrying on would forward packets wrongly.

## Known limitations and next steps

- **IPv6** is not implemented. Poptrie extends naturally (128-bit keys, the same node format); DIR-24-8 does not.
- **`peer_down` scans the whole RIB** (O(prefixes)). A real router keeps a per-peer Adj-RIB-In index. With 200k prefixes the scan is part of the measured 13 ms worst batch.
- **ECMP/add-path:** one best path per prefix, with no multipath load sharing.
- **Next hops are BGP next hops.** There is no recursive resolution through an IGP, and IGP cost is a per-peer constant.
- **No wire protocol:** updates come from a text feed, not BGP sessions over TCP (no OPEN/KEEPALIVE state machine).
- **Damping** uses Cisco defaults for every prefix length. RIPE-580 suggests much gentler settings today; the values are config.
- **The reader drain spins with `yield()`.** A futex/condition-variable wait would save CPU if readers held views for long.

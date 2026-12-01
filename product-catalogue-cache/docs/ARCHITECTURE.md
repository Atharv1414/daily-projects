# Architecture

## Context

Orchard & Loom (an invented UK homeware shop) serves every product page from a catalogue
database. Product records change rarely, but traffic is very uneven: a few hundred best-sellers
take most views, flash sales make a different set of items hot for an hour, search-engine crawlers
walk the whole catalogue in id order, and shoppers flip back and forth between the products they
have just looked at. The cache in front of the database must keep the right 1-5% of the catalogue
in memory under all four patterns, expire prices on time, and stop a cold best-seller from sending
hundreds of identical queries to the database at once.

## Components

```mermaid
flowchart TB
    subgraph API["Product API threads"]
        R1[request] & R2[request] & R3[request]
    end
    R1 & R2 & R3 --> SF{single-flight<br/>in-flight map}
    SF -- one leader per key --> DB[(Catalogue DB<br/>loader)]
    SF --> H[hash_key: FNV-1a + SplitMix64]
    H -- high 32 bits pick shard --> S0 & S1 & SN
    subgraph S0["Shard 0 (own mutex)"]
        M0[hash map<br/>key -> value, expiry]
        P0[EvictionPolicy<br/>W-TinyLFU / ARC / SLRU / LRU]
        W0[TimerWheel<br/>4 x 64 slots]
    end
    S1[Shard 1 ...]
    SN[Shard N-1 ...]
    P0 --- FS[FrequencySketch<br/>4-bit count-min + doorkeeper]
    T[TraceSpec -> generate_trace] --> SIM[simulate / simulate_optimal]
    SIM --> P0
    CLI[pcc compare / sim / demo / repl] --> SIM & SF
```

| Layer | Files | Responsibility |
|---|---|---|
| Domain primitives | `types.hpp`, `hash.hpp`, `random.hpp` | 64-bit keys, deterministic hashing and RNG, Zipf sampling |
| Eviction | `lru_list`, `frequency_sketch`, `policy` | LRU, SLRU, ARC, W-TinyLFU behind one interface |
| Expiry | `timer_wheel`, `clock.hpp` | O(1) TTL scheduling, injectable time |
| Storage | `sharded_cache` | Thread-safe store, single-flight loading, stats |
| Interfaces | `protocol`, `apps/main.cpp` | Text protocol, CLI, simulator front end |
| Evaluation | `workload`, `simulator`, `bench/` | Synthetic traces, Belady optimum, throughput |

## Key decisions and trade-offs

**1. Policy is an interface over 64-bit hashes, not over strings.** Policies only see `Key`
(the hash), so the same code is driven by the trace simulator and by the real cache, and list
nodes stay small. *Rejected:* templating the cache on the policy type. It would remove a virtual
call (~1-2 ns) but makes run-time policy choice (`--policy arc`) and the comparison harness much
clumsier. *Cost:* two different strings with the same 64-bit hash share a slot; the second `put`
replaces the first and a `get` compares the stored string, so a collision causes a miss, never a
wrong value.

**2. W-TinyLFU is the default, even though it does not win every workload.** The comparison
(README) shows SLRU and ARC within a point of W-TinyLFU on most traces and ahead on flash sales at
1% capacity. I kept W-TinyLFU because it degrades most gracefully: its admission filter means a
scan cannot even enter the main space, its memory overhead is a fixed 4.5 KB sketch for 2,000
entries (ARC keeps up to `capacity` ghost keys, roughly 50 bytes each in this implementation),
and its frequency estimate is reusable for "trending" features. The honest result is written up
rather than tuned away.

**3. 4-bit counters packed sixteen to a word, with periodic halving.** Exact counts would need a
hash map the size of the catalogue. 4 bits are enough because admission only compares two
counts, and halving every `10 x width` increments makes the sketch forget yesterday's flash sale.
*Rejected:* a sliding-window exact LFU (too much memory) and no aging (old hits would block new
best-sellers forever).

**4. Doorkeeper Bloom filter.** Half the keys in a crawler trace are seen exactly once. The
doorkeeper records the first sighting in a bit array so those keys never pollute the counters.
It is cleared on each aging cycle.

**5. Sharding with one mutex per shard.** Simple, easy to reason about, and policies stay
single-threaded. *Rejected:* a lock-free hash map with buffered policy updates (Caffeine's
design). It scales better past 8 cores but is far more code and harder to test; the benchmark
shows mutex sharding scaling from 3.5M to 7.8M ops/s at 4 threads, which is well beyond what one
product API instance needs. *Cost:* each shard runs its own policy, so the global eviction order
is approximate and per-shard capacity is rounded up.

**6. Hierarchical timer wheel plus lazy expiry.** The wheel gives O(1) schedule and cancel and
reclaims memory for keys nobody reads again; `get` also checks the expiry time, so correctness
never depends on how often the wheel advances. Cancellation is lazy (a map holds the true
deadline and stale slot entries are skipped) to avoid intrusive list pointers in every entry.
*Rejected:* a min-heap (O(log n) and awkward cancellation) and expiring only on read (stale
entries would occupy capacity and distort eviction).

**7. Single-flight lives outside the shard lock.** The loader is slow I/O, so it must never run
while holding a shard mutex. A separate in-flight map hands followers a `shared_future`; loader
exceptions are delivered to every follower and nothing is cached, so the next call retries.

**8. Our own RNG and Zipf sampler.** `std::uniform_real_distribution` produces different numbers
on libstdc++ and libc++, which would make README numbers impossible to reproduce on CI. A
hand-written xoshiro256** gives bit-identical traces everywhere.

## Testing strategy

* Property tests drive every policy at capacities 1, 2, 7 and 64 through 20,000 random
  hit/miss/remove operations against a reference set (16 parameterised cases).
* The timer wheel is checked against a `std::map` reference model under random schedule, cancel
  and advance calls, and at every level boundary including the overflow list.
* Belady's optimum is verified on a hand-worked trace and asserted to be an upper bound for all
  policies on all workloads.
* Concurrency tests run under AddressSanitizer and UBSan: 16 threads racing on one cold key must
  call the loader exactly once, and parallel readers and writers must keep `hits + misses` equal
  to the number of `get` calls.

## Known limitations and next steps

* Capacity is counted in entries, not bytes. Product records vary from 1 KB to 40 KB; a
  weight-aware policy (Caffeine's `maximumWeight`) is the next step.
* The W-TinyLFU window is fixed at 1%. Caffeine adapts it by hill climbing, which would likely
  recover the flash-sale gap to ARC.
* No defence against hash flooding of the sketch (Caffeine admits a random warm candidate when
  frequencies tie above 5).
* The REPL reads stdin; a real deployment would put the protocol behind a TCP listener with
  per-connection threads or io_uring.
* No persistence: a restart starts cold. Warm-up from a snapshot of the hottest keys would help.

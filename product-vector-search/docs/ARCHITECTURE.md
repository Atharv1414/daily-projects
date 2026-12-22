# Architecture

```mermaid
flowchart TB
    subgraph write [Writes: one at a time]
        U[upsert] --> V[(Unit vectors)]
        U --> T[(Attribute columns)]
        U --> G[(HNSW graph)]
        P[price and stock update] --> T
        D[remove] -->|hide the row| T
        C[compact] -->|repair links, free slots| G
    end
    subgraph read [Searches: many at once]
        Q[Photo embedding + filter] --> S[Sample 2,048 rows<br/>estimate selectivity]
        S --> PL{Planner}
        PL -->|few matches| E[Exact scan]
        PL -->|most rows match| N[Navigate]
        PL -->|in between| H[Two-hop]
        H & N -->|page not full| E
    end
    T --> S
    V & G --> N & H
    V --> E
    G & V & T --> F[(Snapshot<br/>CRC per section,<br/>atomic rename)]
```

## Layers

| Module | Job |
|---|---|
| `distance`, `quantizer` | Vector storage, squared distance, one-byte codes |
| `attributes` | Filter columns, compiled filters, selectivity estimate |
| `hnsw` | The graph: build, search, remove, repair |
| `ivf` | Baseline index |
| `engine` | Product ids, planner, locking, fallback |
| `snapshot` | Save and load, with checks |
| `catalogue`, `evaluation` | Synthetic shop, ground truth, recall and latency |

## Decisions

### 1. Filtering happens inside the search, and a planner decides how

Searching first and filtering afterwards is the obvious design and the wrong one. With six brands selected, 97.5% of result pages came back short, because the 64 nearest products rarely include ten from those brands.

There are two ways to filter during the walk:

- **Navigate** scores every neighbour and keeps the matching ones. It has the best recall, but the work grows as one over the share of rows that match.
- **Two-hop** (the idea behind ACORN, Patel et al., 2024) scores matching rows only and steps through a rejected neighbour to *its* neighbours. Work barely grows, but matching rows can form islands it never reaches.

Neither wins everywhere, and when almost nothing matches, scanning the matches beats both. The planner estimates the matching share from 2,048 evenly spaced rows, predicts nanoseconds for each plan from five fitted constants, and takes the cheapest. The exact scan is allowed to cost 25% more, because its answer is certain.

*Rejected:* a bitmap of matching rows for every query. Checking 100,000 rows costs about 150 µs, twice a whole unfiltered search. *Rejected:* a separate graph per category. It is quick for that one filter and useless for price or brand.

### 2. A dry walk falls back to the exact scan

Selectivity doesn't tell the whole story. A photo of a rug filtered to "cushions" starts in a region with no cushions at all. Two-hop runs dry after about 6 µs, returns too few results, and the engine then scans the matches. A shopper sees a short page only if the shop has nothing else to show.

What this doesn't catch: a walk that fills the page from the wrong island. That is where the last 1 to 3% of recall goes.

### 3. Deleting is hide, then repair

`remove` marks the row dead, so no filter accepts it, and leaves the node as a stepping stone. `compact` later takes dead nodes out: each neighbour of a dead node picks new links from its remaining links and the dead node's own, using the same rule as a fresh insert. That costs about 54 µs a product.

*Rejected:* rebuilding every night. Recall after replacing half the catalogue was within a point of a rebuild, and nothing has to be swapped.

### 4. Every node stays reachable, by construction

HNSW can strand nodes. A test with 300 identical vectors (sellers sharing a supplier's photo) lost nearly all of them: every distance ties, so the same few nodes win every link. After a build or a compaction, a walk from the entry point finds stranded nodes. They are linked again, and any still stranded are *spliced*: `near → last` becomes `near → node → last`. The only links dropped belong to a node nothing could reach, so reachable nodes can't be lost and the pass always finishes.

A single `upsert` guarantees the new node a way in, but it can strand an older one until the next `compact`.

### 5. One-byte codes for walking, full vectors for ranking

One grid is shared by all dimensions, so the distance between codes is proportional to the real distance and is pure integer arithmetic. The walk uses codes; the survivors are re-ranked on full vectors. That halves search time at the same recall. It doesn't save memory here, since the full vectors stay in RAM. They could be memory-mapped, as they are touched only 64 times a query.

*Rejected:* product quantisation. It compresses further, but needs lookup tables per query and training per catalogue, and 96 dimensions fit in RAM either way.

### 6. Locks

Bulk build is parallel, with 1,024 striped mutexes over nodes. No thread holds two stripes, so there is no lock order to get wrong. Node levels come from hashing the slot, not from a shared random stream, so they don't depend on thread timing (the links do; a single-threaded build is reproducible).

In service, searches share a `std::shared_mutex` and writes take it alone. Reads need no per-node locks and stay simple. The price is that an insert (about 180 µs) stops searches while it runs: p99 went from 111 µs to 348 µs with 186 inserts a second. ThreadSanitizer is clean on the parallel build and the mixed read/write test.

*Rejected for now:* lock-free reads with epoch reclamation. It would remove that stall and is much harder to show correct.

### 7. Snapshots distrust their input

Each section has a length and a CRC-32. After that, every link must point at an existing linked node on a high enough level, because a wrong id in a graph is an out-of-bounds read, not a wrong answer. Files are written beside the old one and renamed. Tests flip bytes across the whole file and cut it at several points.

## Limitations

- **The embeddings are synthetic.** They are built to have categories, shared styles and a shift between studio and phone photos, but recall on real image embeddings will differ and the breadth would need choosing again.
- **Writes since the last snapshot are lost in a crash.** A write-ahead log is the next step.
- **The planner's constants were fitted on one laptop** at 100,000 products and 96 dimensions, on the same scenarios the README reports.
- **Selectivity below about 0.1% is estimated as zero** by the sample. That leads to the exact scan, which is the right plan there anyway.
- **One machine.** Sharding by hash and merging top-k would be the way past RAM.
- Snapshots are little-endian only, checked at compile time.

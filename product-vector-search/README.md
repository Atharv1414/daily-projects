# 🛋 Product Vector Search

A C++20 search engine behind a "find something like this" button. A shopper photographs a rug, and it finds the closest matches among 100,000 products in about 70 µs with 98.8% recall. It also handles what makes the problem hard in a real shop: "like this, but under £120 and in stock". The index (HNSW), the filter planner, the compression, live updates and the file format are written from scratch, with no libraries beyond the standard one.

## 🏛 Architecture

```mermaid
flowchart LR
    Q[Photo embedding<br/>+ filters] --> S[Estimate how many<br/>products match]
    S --> P{Planner}
    P -->|almost all| N[Graph walk]
    P -->|some| T[Two-hop walk<br/>through non-matches]
    P -->|few| E[Exact scan]
    N & T -->|page not full| E
    N & T & E --> R[Top 10]
    W[New products, prices,<br/>stock, delistings] --> I[(Graph, vectors,<br/>attribute columns)]
    I --> N & T & E
    I <--> F[(Checked snapshot)]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, ThreadSanitizer, clang-format, `std::shared_mutex`, `std::jthread`

## 🧩 The problem

Larkspur & Finch, an invented homeware marketplace, turns product photos into lists of 96 numbers (embeddings), where similar items sit close together. Finding the nearest is easy to do slowly. The shop needs it:

1. **Fast**, on every product page.
2. **With filters.** The usual shortcut is to find the 64 nearest and then drop those that don't match. Ask for six brands and that leaves 97.5% of result pages short, with suitable products still on the shelf.
3. **On a catalogue that never sits still.** Prices and stock change all day, and products come and go.

## ✨ Features

- **HNSW graph index** with parallel build: 100,000 products in 3 seconds on 8 threads.
- **Filter planner:** estimates how many products match, predicts the cost of three strategies and picks one. If a graph walk comes up short, an exact scan finishes the page.
- **One-byte vectors** for walking the graph and full vectors for the final ranking: half the time at the same recall.
- **Live updates:** price and stock changes don't touch the graph. Delisted products vanish at once, and the graph is repaired later without a rebuild.
- **No lost products:** a check after every build and repair guarantees each product can be reached, even when 300 listings share one photo.
- **Snapshots** with checksums, atomic replacement and validation of every link. Loads 100,000 products in 0.2 s.
- **Measured against baselines:** an exact scan and an IVF (k-means) index are included.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/pvs search --like 4242 --max-price 120 --in-stock
./build/release/pvs recall      # against an exact scan and IVF
./build/release/pvs filters     # filter strategies and the planner
./build/release/pvs churn       # delist, repair, restock, compare with a rebuild
./build/release/pvs mixed       # searches while products change
./build/release/pvs build --quantised --out shop.pvs && ./build/release/pvs search --index shop.pvs
```

## 📟 Example output

Release build on an Apple M2 laptop. The catalogue is synthetic, and query photos are shifted away from the studio shots.

```text
A shopper photographs
      #4242    rugs          Dunlin & Co      GBP   108.77  in stock

Closest matches
   1. #4242    rugs          Dunlin & Co      GBP   108.77  in stock  similarity 0.925
   2. #19491   rugs          Dunlin & Co      GBP   113.86  in stock  similarity 0.837
   3. #97055   rugs          Linnet & Co      GBP    98.95  in stock  similarity 0.829
   4. #2154    rugs          Dunlin House     GBP    46.00  in stock  similarity 0.776
   5. #30038   rugs          Alder Home       GBP   108.31  in stock  similarity 0.768

Plan: navigate (about 65.4% of products match), 2107 distances, 959 us
```

That query took longer than the averages below because it was the first after loading, with cold caches.

### Speed and accuracy, no filter

Recall@10 is the share of the true ten nearest that came back, over 1,000 photos.

| Index | Recall@10 | Mean | p99 |
|---|---:|---:|---:|
| Exact scan | 100.0% | 1,273 µs | 1,420 µs |
| IVF, 8 of 256 cells | 94.9% | 187 µs | 300 µs |
| IVF, 16 of 256 cells | 99.5% | 360 µs | 557 µs |
| HNSW, breadth 64 | 98.8% | 72 µs | 94 µs |
| HNSW, breadth 256 | 99.8% | 223 µs | 329 µs |
| **HNSW + one-byte codes, breadth 64** | **99.2%** | **35 µs** | **47 µs** |
| HNSW + one-byte codes, breadth 256 | 99.7% | 132 µs | 169 µs |

With 8 clients at once it answers about 64,000 queries a second, or 118,000 with codes.

### Filters: no single strategy wins

Recall@10 and mean time over 400 photos per row. "Filter after" is the usual shortcut.

| Filter | Products matching | Filter after | Navigate | Two-hop | Exact scan | **Planner** |
|---|---:|---:|---:|---:|---:|---:|
| In stock | 81.9% | 98.4%, 72 µs | 98.4%, 86 µs | 98.7%, 140 µs | 1,237 µs | **98.4%, 88 µs** |
| Under £45 | 46.4% | 74.2%, 70 µs | 98.1%, 279 µs | 93.6%, 133 µs | 1,299 µs | **97.1%, 187 µs** |
| Six brands | 4.9% | 26.7%, 76 µs | 99.9%, 682 µs | 99.1%, 190 µs | 445 µs | **99.1%, 197 µs** |
| Same category | 9.9% | 98.4%, 70 µs | 99.9%, 75 µs | 96.7%, 69 µs | 607 µs | **99.9%, 88 µs** |
| Same category, ±20% price, in stock | 1.7% | 83.2%, 71 µs | 99.9%, 494 µs | 96.5%, 227 µs | 233 µs | **100.0%, 224 µs** |
| A *different* category | 6.8% | 0.0%, 71 µs | 98.8%, 5,425 µs | 5.0%, 6 µs | 453 µs | **100.0%, 451 µs** |
| One brand in one category | 0.2% | 40.4%, 72 µs | 100.0%, 8,531 µs | 92.8%, 164 µs | 160 µs | **100.0%, 162 µs** |

- **Filtering afterwards is fast and wrong.** Its recall falls to 27% on six brands and to nothing when a shopper photographs a rug and asks for matching cushions.
- **The planner is never the worst, and it takes the exact answer when the costs are close.** Its weakest row is "under £45", where it gives up a point of recall for time, and where 3.5% of queries need the exact scan, which takes p99 to 1.3 ms.
- **How many products match isn't the whole story.** "Same category" and "a different category" match similar shares, but navigating costs 75 µs for one and 5,425 µs for the other. The planner can't see that difference in advance. The fallback is what saves it.

### Half the catalogue replaced, no rebuild

```text
  after                                  live   hidden   recall  mean us   lost
  bulk build                           100000        0    98.9%       73      0
  round 1: repaired, 10% new           100000        0    95.6%       61      0
  round 3: repaired, 10% new           100000        0    98.0%       62      0
  round 5: repaired, 10% new           100000        0    97.7%       60      0
  the same products, rebuilt           100000        0    98.2%       72      0

Repair: 54 us per delisted product. Insert: 180 us per product. Rebuild: 2.9 s on 8 threads.
```

Recall dipped by three points after the first round and recovered to within a point of a fresh build.

### Searching while the shop changes

Four searching threads. Price and stock updates barely show. Inserts block searches for their 180 µs, which is visible at p99.

| Meanwhile | Queries/s | p50 | p99 |
|---|---:|---:|---:|
| Nothing | 50,701 | 78 µs | 111 µs |
| 2,909 price and stock updates a second | 43,474 | 84 µs | 177 µs |
| 186 new products a second | 47,151 | 79 µs | 348 µs |

## 🏗 Project structure

```text
product-vector-search/
├── include/pvs/          # public headers
│   ├── distance.hpp      # vector storage and squared distance
│   ├── quantizer.hpp     # one-byte codes
│   ├── attributes.hpp    # filter columns, compiled filters, selectivity
│   ├── hnsw.hpp          # graph and its three kinds of walk
│   ├── ivf.hpp           # k-means baseline
│   ├── engine.hpp        # planner, updates, locking, fallback
│   ├── snapshot.hpp      # file format
│   ├── catalogue.hpp     # synthetic marketplace
│   └── evaluation.hpp    # ground truth, recall, latency
├── src/                  # implementations
├── apps/main.cpp         # the pvs command
├── tests/                # 76 GoogleTest cases
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Algorithms from the literature, made practical:** HNSW and two-hop filtering, plus the parts papers leave out: deletes, repair, duplicates and a guarantee that nothing gets lost.
- **Performance work backed by measurement:** loops written so that compilers vectorise them without intrinsics, integer distances, a fitted cost model, and p99 as well as averages.
- **Concurrency:** a parallel build with striped locks that never nest, and many readers alongside one writer. Checked with ThreadSanitizer.
- **Defensive file handling:** checksums, bounds checks on every link, atomic replacement, and tests that corrupt files on purpose.
- **Safe, modern C++:** concepts, `std::span`, RAII, `[[nodiscard]]`, no raw `new`, and strict warnings as errors under GCC and Clang.
- **Honest evaluation:** exact ground truth, two baselines, and the cases where the design does worse.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev -j 8   # Debug + ASan/UBSan
```

76 tests cover distances at awkward sizes, filters, recall against brute force on 1 and 4 threads, graph repair (including losing the entry point and removing everything), duplicate photos, the planner, the fallback, all five strategies with and without codes, searches during writes, and damaged snapshot files.

## 📄 License

MIT. Larkspur & Finch, its brands and its products are invented.

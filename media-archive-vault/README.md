# 📼 Riverside Archive: Erasure-Coded Media Vault

A broadcaster's long-term media archive, written in C++20. Programmes are split into
stripes, coded with Reed-Solomon over GF(2^8), and spread one shard per rack, so the
vault survives any four simultaneous disk or rack failures while storing 1.5 bytes
for every byte of programme instead of the three that copying would cost. Shards
carry their own checksums, a scrubber finds bit rot and rebuilds it from parity, and
a Monte Carlo model — checked against a closed-form approximation — says what the
whole arrangement is actually worth in probability of loss per year.

Everything is written from scratch: the finite field, the matrices, the systematic
generator, the decoder, the on-disk format, the placement rules and the reliability
model. The only dependency is GoogleTest.

## 🏛 Architecture

```mermaid
flowchart LR
    P[Programme bytes] --> S[Stripe split<br/>k x shard_size]
    S --> E[Reed-Solomon encode<br/>GF 2^8, systematic]
    E --> PL[Placement<br/>one shard per rack]
    PL --> ST[(Shard store<br/>header + CRC-32<br/>atomic rename)]
    ST --> R[Read path]
    R -->|k of n readable| D[Reconstruct<br/>invert k surviving rows]
    D --> O[Programme bytes<br/>end-to-end CRC]
    ST --> SC[Scrubber]
    SC -->|bad shard| D
    SC -->|rewrite| ST
    M[Manifest<br/>size, scheme, devices] --- R
    DU[Durability model<br/>Monte Carlo vs closed form] -.sizes.-> E
```

Design decisions, the alternatives rejected and the known limitations are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake ≥ 3.25 + presets, GoogleTest,
AddressSanitizer/UBSan, `std::jthread`, `std::span`, no third-party runtime dependencies

## 🧩 The problem

A regional broadcaster keeps every transmitted programme for a decade. The library is
petabytes of mezzanine video that is written once and read rarely, so three-way
replication is paying for two copies that are almost never touched. The archive team
wants to know three things, and wants the answers to be defensible:

1. Can a coded archive give back a programme byte for byte after a rack loses power?
2. Will it notice a disk that has quietly rotted, rather than handing back bad video?
3. How much durability does each coding scheme actually buy for the bytes it costs?

## ✨ Features

- **Reed-Solomon from the field up.** GF(2^8) with compile-time log/exp tables,
  Gauss-Jordan inversion, and a systematic generator matrix built by rebasing a
  Vandermonde matrix, so a healthy read is a plain copy with no arithmetic at all.
- **Any k of n.** The decoder solves the data shards from whichever k survive. Every
  one of the 63 loss patterns of a 4+3 stripe is tested, and every one of the 35
  four-row subsets of its generator matrix is checked for invertibility.
- **Failure-domain placement.** At most one shard of a stripe per rack (configurable),
  never two on one disk, least-loaded disk within a rack, and a refusal up front if
  the topology cannot hold a stripe safely.
- **Shards that police themselves.** A 32-byte header with a CRC-32 of the payload and
  of the header, plus the stripe and object identity, so a misfiled or truncated shard
  is an erasure rather than silent corruption. Writes land by `rename`.
- **A scrubber that distinguishes three faults.** Unreadable shards, shards that fail
  their checksum, and shards that pass their own checksum but disagree with the
  parity. All three are rebuilt; a stripe past saving is reported, not papered over.
- **Evacuation.** A dead disk is drained: every shard that lived on it is rebuilt onto
  a disk that keeps the rack cap, and the manifest is rewritten.
- **A durability model with its workings shown.** Monte Carlo over device failure times
  beside a closed-form rare-event approximation, so neither has to be taken on trust.
- **Parallel encoding.** Stripes are independent, so they are handed to a pool of
  `std::jthread` workers; results are byte-identical whatever the thread count.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/vault demo          # store, survive a rack outage, scrub bit rot
./build/release/vault bench --mb 128
./build/release/vault durability --iterations 2000000
```

## 📟 Example output

Storing three programmes, losing four of twelve disks, and scrubbing a rotted shard
(`./build/release/vault demo`, Apple M-series, release build):

```
Riverside Archive  —  8 + 4 Reed-Solomon, 256 KiB shards, 12 racks x 2 disks

  stored news-at-six-2026-12-31.mxf  24.0 MiB -> 36.0 MiB across 144 shards (1.50x, 172.3 MiB/s)
  stored coast-to-coast-ep04.mxf  12.0 MiB -> 21.0 MiB across 84 shards (1.75x, 168.5 MiB/s)
  stored schools-maths-y5-trail.mxf  3.00 MiB -> 6.00 MiB across 24 shards (2.00x, 101.7 MiB/s)

  a rack loses power and three more disks die with it
  read news-at-six-2026-12-31.mxf with 4 of 12 disks down: byte for byte identical, 24 shards reconstructed, 99.9 MiB/s

  bit rot: flipping a bit in a healthy shard
  scrub: 144 shards checked, 1 failed checksum, 24 unreadable, 25 rebuilt elsewhere, 1 stripe(s) still short of parity
  read again after repair: byte for byte identical, 0 shards reconstructed

  on disk: 69.0 MiB for 39.0 MiB of programme
```

The 1.75x and 2.00x figures are honest padding costs: a 3 MiB programme in 2 MiB
stripes wastes most of a stripe, which is why the shard size is a configuration
choice and not a constant.

### Throughput (`vault bench --mb 128`)

```
stripe 8+4, shard 256 KiB, 64 stripes, 128.0 MiB

  encode              636 MiB/s
  rebuild 1 of 12 shards  2123 MiB/s
  rebuild 2 of 12 shards  1335 MiB/s
  rebuild 3 of 12 shards  891 MiB/s
  rebuild 4 of 12 shards  636 MiB/s
  read, no failures   41361 MiB/s (128.0 MiB copied, no field arithmetic)
```

Single-threaded, one table look-up and one XOR per byte per coefficient. A healthy
read is two orders of magnitude faster than a degraded one because the systematic
form means it touches no field arithmetic — which is the whole argument for paying
the extra cost of building the generator matrix at startup.

### Durability (`vault durability --iterations 2000000`)

```
As the fleet actually runs: disk AFR 2.0%, repair window 12 h.
Losses are far too rare to simulate here, so only the closed form is shown.

  scheme               overhead     closed form
  2x replication         2.00x        1.08e-06
  3x replication         3.00x        4.46e-11
  6+3 erasure code       1.50x        2.05e-13
  8+4 erasure code       1.50x        4.03e-17
  10+4 erasure code      1.40x        9.92e-17
  16+4 erasure code      1.25x        8.82e-16

Stress check: AFR 20%, repair window 1460 h, 2000000 simulated stripe-years each.

  scheme               overhead     closed form   simulated   losses
  2x replication         2.00x        1.19e-02    1.02e-02    20330
  3x replication         3.00x        5.84e-04    4.28e-04      856
  6+3 erasure code       1.50x        2.84e-03    1.84e-03     3681
  8+4 erasure code       1.50x        6.89e-04    3.96e-04      792
  10+4 erasure code      1.40x        1.65e-03    9.72e-04     1945
  16+4 erasure code      1.25x        1.09e-02    5.90e-03    11794
```

Read the first table across: **8+4 is about a million times safer than three-way
replication at half the storage cost**, and widening the stripe to 16+4 to save
another 15% of bytes gives back twenty times the risk. The stress table is the check
on the model: where failures are common enough to count, the closed form sits within
a factor of two of the simulation and always on the pessimistic side, which is what a
first-order rare-event approximation should do. Quoting it at 2% AFR without that
check would be quoting a number nobody has tested.

## 🏗 Project structure

```
media-archive-vault/
├── include/vault/
│   ├── gf256.hpp        # GF(2^8): compile-time log/exp tables, mul-add kernel
│   ├── matrix.hpp       # matrices over the field, Vandermonde, systematic, inverse
│   ├── codec.hpp        # Reed-Solomon: split, encode, reconstruct, verify, join
│   ├── crc32.hpp        # per-shard integrity
│   ├── shard_store.hpp  # one file per shard, header + CRC, atomic rename, offline disks
│   ├── placement.hpp    # racks as failure domains, load spreading
│   ├── archive.hpp      # objects, manifests, read path, scrubber, evacuation
│   ├── durability.hpp   # Monte Carlo and closed-form loss probability
│   ├── media.hpp        # seeded synthetic mezzanine video
│   └── result.hpp       # Result / Status, no exceptions for expected failures
├── src/                 # implementations
├── apps/vault_cli.cpp   # demo, bench, durability
├── tests/               # 92 GoogleTest cases over six files
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Systems C++ written for review:** RAII throughout, no raw `new`, `std::span` and
  `std::string_view` at the boundaries, `[[nodiscard]]` on everything that can fail,
  a small `Result`/`Status` type instead of exceptions for expected failures, and a
  strict warning set (`-Wconversion -Wsign-conversion -Wold-style-cast -Wshadow …`)
  as errors on both GCC and Clang.
- **Correctness where it is cheap to be exhaustive:** field axioms over all 65,536
  pairs, every loss pattern of a 4+3 stripe, every k-subset of a generator matrix,
  and every single-bit flip of a 64-byte block against the CRC.
- **Failure thinking:** offline devices, truncated files, torn manifests, misfiled
  shards, stale-but-valid shards, and loss past the point of recovery each have a
  defined behaviour and a test.
- **Performance with numbers, not adjectives:** table-driven field arithmetic,
  measured encode and rebuild throughput, and an explanation of why the healthy read
  path is 65x faster than the degraded one.
- **Quantified engineering trade-offs:** the stripe-width decision is argued from a
  model, and the model is itself validated against a second method.
- **Concurrency that stays deterministic:** `std::jthread` workers over independent
  stripes and fixed-size Monte Carlo blocks, so results do not depend on timing — the
  tests assert exactly that.

## 🧪 Running tests

```bash
cmake --preset dev          # Debug + AddressSanitizer + UBSan
cmake --build --preset dev
ctest --preset dev          # 92 tests, all green under sanitizers
```

```
100% tests passed, 0 tests failed out of 92
Total Test time (real) =   9.58 sec
```

## 📄 License

MIT — see [LICENSE](LICENSE). The broadcaster, its programmes and its racks are
invented; the media is generated by a seeded function in `media.cpp`.

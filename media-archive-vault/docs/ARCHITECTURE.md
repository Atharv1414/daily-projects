# Architecture

## Layers

```mermaid
flowchart TB
    subgraph Interface
      CLI[vault CLI<br/>demo / bench / durability]
    end
    subgraph Objects
      AR[Archive<br/>put, get, scrub, evacuate]
      MF[Manifest<br/>size, scheme, device per shard]
    end
    subgraph Coding
      RS[ReedSolomon<br/>split / encode / reconstruct / verify]
      MX[Matrix over GF 2^8<br/>Vandermonde, systematic, inverse]
      GF[gf256<br/>compile-time log and exp tables]
    end
    subgraph Storage
      PLC[Placement<br/>racks as failure domains]
      SS[ShardStore<br/>header + CRC-32, atomic rename, offline disks]
    end
    subgraph Modelling
      DU[Durability<br/>Monte Carlo and closed form]
      MD[Synthetic media generator]
    end
    CLI --> AR
    CLI --> DU
    CLI --> MD
    AR --> RS
    AR --> MF
    AR --> PLC
    AR --> SS
    RS --> MX --> GF
```

Each layer only knows the one below it. `ReedSolomon` has never heard of a disk;
`ShardStore` has never heard of parity. That is what lets the codec be tested
exhaustively in memory and the store be tested against torn files, without either
test needing the other half of the system.

## The read path, in order

1. Load the manifest. A manifest that does not parse is an error, never a guess.
2. For each stripe, read all n shards. Three outcomes are folded into one: offline
   device, missing file, failed checksum — each becomes "this shard is absent".
3. If fewer than k shards survive, fail with `kTooManyMissing` and say how many were
   readable. No partial video is ever returned.
4. If between k and n−1 survive, take the first k, select those rows of the generator
   matrix, invert, and solve for the missing data shards.
5. Concatenate the data shards, trim to the recorded length, and check the
   end-to-end CRC of the whole object before handing anything back.

Step 5 matters more than it looks. Per-shard checksums catch rot inside a shard, but
only an object-level checksum catches a manifest that points at the right shards of
the wrong object, or a decoder bug that produces self-consistent nonsense.

## Design decisions and what was rejected

**Systematic generator from a rebased Vandermonde matrix, not Cauchy.**
A Vandermonde matrix guarantees every square submatrix is invertible, which is the
property the decoder needs. Multiplying by the inverse of its top k×k block makes the
first k rows the identity, so the data shards are literal bytes and a healthy read
copies rather than computes: 41 GB/s against 0.6 GB/s. A Cauchy matrix would give the
same guarantee with cheaper construction and is friendlier to bit-matrix (XOR-only)
implementations, but construction happens once per archive and the XOR-only variant
would have meant writing a second arithmetic layer. *Rejected for now, noted as the
natural next step if encode throughput ever matters more than clarity.*

**Table-driven GF(2^8), not SIMD.**
`mul_row` builds a 256-byte table per coefficient and the inner loop is one look-up
and one XOR per byte. The production answer is a split-table SIMD kernel (`vpshufb`
or NEON `vtbl`), worth 5–10x. It was rejected deliberately: it is architecture
specific, hard to read, and this project is meant to show that the maths and the
failure handling are right. The structure leaves exactly one function to replace.

**Parallelism by stripe, not within a stripe.**
Stripes are independent and a real object has hundreds of them, so a work-stealing
loop over stripes gets the whole machine with no shared mutable state and no locks on
the hot path. Splitting a single stripe across threads would help only for the first
few megabytes of an object and would need the encoder to be re-entrant over shard
slices.

**`Result`/`Status`, not exceptions.**
A missing shard is an expected outcome, not an error in the program. Exceptions are
kept for genuine programming mistakes: out-of-range matrix access and impossible
dimensions throw, everything else returns. The cost is noisier call sites; the gain
is that the control flow of degraded reads is visible in the code.

**One file per shard, replaced by `rename`.**
A reader sees the whole old shard or the whole new one, never a half-written file,
and a crash during repair leaves a `.tmp` that nothing points at. The alternative —
packing many shards into one appendable file per disk — is what real systems do for
small objects, since a 256 KiB shard is a wasteful file. For archive-sized media,
one file per shard keeps the failure model trivially explainable.

**Racks as the failure domain, with a hard refusal up front.**
`Archive::open` fails if the topology cannot hold a whole stripe inside the rack cap,
rather than accepting it and silently piling five shards into one rack. The policy is
a single number (`max_shards_per_rack`) because richer hierarchies (site, row, rack,
shelf) would need a tree and a placement solver, which is a project of its own.

**The scrubber trusts parity over a lone shard.**
A shard that passes its own checksum but disagrees with the parity is the awkward
case: either the shard is a stale survivor of an interrupted rewrite, or the parity
is. The archive is append-only, so a mismatch means the shard was rewritten with the
wrong payload, and parity — which agrees with k−1 other shards — is taken as truth.
With m ≥ 2 the shard that disagrees could be identified rather than assumed; that is
the honest next improvement.

## Validating the durability model

Two independent methods, both in `durability.cpp`:

- **Monte Carlo.** Draw an exponential failure time per device, keep those inside a
  year, sort them, and ask whether any window of `repair_hours` holds more than m
  failures. Fixed blocks with per-block seeds make the answer independent of thread
  count — asserted by a test.
- **Closed form.** n chances of a first failure in the year, each followed by a
  binomial race: the probability that at least m of the other n−1 devices also fail
  inside the repair window.

At realistic rates the probabilities are around 1e-17 and no simulation can reach
them, so the CLI prints the closed form alone and says so. At a stress setting where
losses are countable, the two agree within a factor of two, with the closed form
consistently the more pessimistic — the expected behaviour of a first-order
approximation that ignores repair-time overlap in its favour.

## Known limitations

1. **Manifests are not themselves coded.** One text file per object, replaced
   atomically. Losing the manifest directory loses the index, though the shards
   remain. A real system would store the manifest in a replicated metadata service,
   or stamp enough of it into every shard header to rebuild the index by scanning.
2. **No real I/O concurrency control.** Two processes writing the same object would
   race; the archive assumes a single writer, and the append-only rule is enforced
   only by a file-exists check, not by a lock.
3. **`fsync` is not called.** Writes are flushed and renamed, which protects against a
   crashed process but not against a power cut with a lying disk cache.
4. **Repair reads the whole stripe.** Rebuilding one shard costs k shards of reading.
   Local reconstruction codes (LRC) and regenerating codes exist precisely to cut
   that cost, and are the right answer for a fleet where single-disk failure is the
   common case.
5. **The shard size is fixed per archive**, so small objects waste up to a stripe of
   padding — 2.00x overhead for a 3 MiB programme in the demo, against 1.50x for a
   24 MiB one. Real archives pack small objects together before coding.
6. **The failure model assumes independence.** Correlated failures — a bad firmware
   batch, a shared power feed, a flooded machine room — are exactly what the rack cap
   is for, but they are not in the probability model.

## Next steps

- Cauchy bit-matrix encoding with a SIMD split-table kernel, benchmarked against the
  current loop at the same correctness tests.
- Identify, rather than assume, the odd shard out when parity disagrees with m ≥ 2.
- A background scrub scheduler with a bandwidth budget, instead of scrubbing on
  demand.
- Local reconstruction codes, measured by repair traffic per failed disk.

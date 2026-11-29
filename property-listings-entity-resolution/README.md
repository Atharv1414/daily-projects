# 🏘 Property Listings Entity Resolution

An incremental data pipeline that takes daily feeds from three fictional UK property portals (CSV, JSON lines and XML) and works out which listings are the same home. It produces one "golden record" per property, recording which listing each value came from. The matcher is a Fellegi-Sunter model whose parameters are learned without labels using expectation-maximisation (EM). Clustering applies cannot-link rules, property ids stay stable from run to run, and the results are measured against a hidden ground truth and compared with the exact-key join most teams start with.

## 🏛 Architecture

```mermaid
flowchart LR
    F1[homefinder.csv] & F2[nestwise.jsonl] & F3[agent.xml] --> I[Ingest<br/>pydantic validation,<br/>file-hash idempotency]
    I -->|bad rows| Q[(quarantine)]
    I --> B[(bronze_listing)]
    B --> N[Normalise<br/>address parser, postcodes,<br/>abbreviations]
    N --> S[(silver_listing<br/>SCD2 history)]
    S --> K[Blocking<br/>postcode · number+street ·<br/>sorted neighbourhood]
    K --> C[Compare<br/>Jaro-Winkler, levels]
    C --> M[Fellegi-Sunter<br/>EM-learned m/u]
    M --> E[(match_edge)]
    E --> U[Cluster<br/>union-find + cannot-link]
    U --> ID[Stable ids<br/>merge/split lineage]
    ID --> G[(gold_property<br/>golden records + provenance)]
    S --> P[[gold_price_event view]]
```

The design write-up is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Engineer · **Stack:** Python, DuckDB (SCD2, QUALIFY, schema migrations), Pydantic v2, NumPy (vectorised EM), matplotlib, pytest + Hypothesis

## 🧩 The problem

A property data business buys listings from several portals. The same house appears three times: once as "Flat 2, 14 Hyde Park Rd, Leeds LS6 2AB", once as "14B HYDE PARK ROAD" with no postcode, and once in an agent's XML at a price £5,000 lower. If you count listings you double-count homes. If you join on the address string you miss most duplicates. If you join too loosely, the house next door at a similar price gets merged in. Downstream teams also need a property id that doesn't change every night.

The question: **how many distinct homes are actually for sale, what is each one's best current description, and how do we keep that answer correct and stable as new feeds arrive every day?**

## ✨ Features

- **Ingest from three formats.** Each format has its own parser. Validation with Pydantic sends bad rows (POA prices, broken JSON, empty addresses) to a quarantine table with the reason. A file whose SHA-256 has been seen before is skipped, so rerunning a day does nothing.
- **UK address normalisation.** It handles flats ("Flat 2, 14…" and "14B…"), house names, number ranges, postcodes written in any case or spacing, abbreviations (Rd, Gdns, Cres), and "St" read as STREET at the end of a street name but SAINT at the start.
- **Change data capture.** A row hash detects new and changed listings. Silver keeps SCD2 history (`valid_from` and `valid_to`), and price history comes from a `QUALIFY lag()` view.
- **Three blocking passes:** by postcode, by number plus a phonetic street code within a town, and by sorted neighbourhood. They cut comparisons by more than 95% while keeping more than 97% of true pairs (both are tested). Oversized blocks are skipped and logged. On incremental runs, only pairs that involve a new or changed listing are compared.
- **Fellegi-Sunter matching.** It uses Jaro-Winkler (written out in the code and property-tested), agreement levels per field, u estimated from random pairs within the same town, and m and the prior estimated by vectorised EM. Every match weight can be broken down per field, in bits.
- **Constrained clustering.** Union-find is followed by cannot-link rules (two different house or flat numbers can never be the same home). A cluster that breaks a rule is rebuilt greedily from its strongest edges.
- **Stable entity ids.** Ids survive reruns. A merge keeps the oldest id, and in a split the largest part keeps it. Every change is logged in `entity_lineage`.
- **Survivorship with provenance.** Postcode and bedrooms come from a majority vote with ties going to the most trusted source, the address from the most trusted feed, and the price and status from the newest observation. Each golden field records the listing it came from.
- **Automatic refit.** The model is re-estimated when the data has more than doubled since it was last fitted.
- **Honest evaluation.** Pairwise and B-cubed precision and recall are compared with an exact-key baseline. The threshold was **chosen on a validation seed and reported on a separate test seed**.
- **Operational details.** Each run is one transaction and rolls back completely on failure. Schema migrations are versioned, there are stage timings, a `run_log`, and configuration through `PLER_*` environment variables.

## 🚀 Quick start

```bash
cd property-listings-entity-resolution
pip install -e ".[dev]"
pler demo              # generate 8,000 homes x 5 days, run every day, rerun day 5, evaluate, draw charts
pler generate --properties 20000 --days 5 && pler run && pler evaluate   # step by step
```

## 📟 Example output

This is real output from `pler demo` on the held-out test seed (2025), with 8,000 true properties and 33,424 feed rows over five days:

```
 run files accepted quarantined    new changed    pairs matches review entities merges  secs
   1     3      978           4    978       0     5386     175   2724      814      0   1.5
   2     3     2873           4   1915      74    20006    1339  15338     2098      8   3.6
   3     3     5868           4   3031     211    54601    6939  37971     3672     34   5.8
   4     3     8870           4   3109     477    69158    8485  53468     5279      8   6.2
   5     3    14815           4   6071    1476   267011   54821 194160     7843     24  13.1
rerun of day=05: 0 files loaded, 3 skipped as already seen, 0 new listings, 7843 entities (unchanged)

                         pairwise P pairwise R     F1  B3 F1 entities
exact-key baseline            0.995      0.820  0.899  0.954    9,154
Fellegi-Sunter + EM           0.906      0.986  0.944  0.982    7,843
true properties                                                 7,998
best threshold on this data: 15.0 (F1 0.952); configured: 14.0
```

## 📊 Key insights

- **The exact-key join says there are 9,154 homes; there are 7,998.** It overstates stock by 14%, because it misses 18% of duplicate pairs (recall 0.820). Entity resolution finds 7,843, which is within 2% of the truth, with recall of 0.986.
- **The cost is precision: 0.906 against 0.995.** Most of the errors are over-merges inside one building or street where house numbers are missing on one side, so the cannot-link rule can't fire. For a stock count that is the better trade. For valuations, where merging two homes is worse than missing a duplicate, raise `PLER_MATCH_THRESHOLD`. The curve below shows the cost of doing so.
- **Run 5 refits the model**, because the data doubled. That is why it compares 267k pairs where the earlier incremental runs compared only those involving new rows. A rerun of the same files changes nothing.
- **What EM learned.** A full postcode match is worth +5.8 bits and an exact street +5.4 bits. EM's estimate of m for "house number agrees" is implausibly low (0.1), because the latent class it found looks more like "same street" than "same property". The cannot-link rule on numbers is what stops that from merging neighbours. This is the main limitation, and ARCHITECTURE.md covers the fix.

| Evidence per field and level | Precision and recall against the threshold |
|---|---|
| ![field weights](docs/field_weights.png) | ![threshold curve](docs/threshold_curve.png) |

![match weight distribution](docs/match_weights.png)

Ten broken rows per bad feed were quarantined with reasons (`asking_price: not a price`, `address: String should have at least 3 characters`). The largest golden record combines 8 listings from all three portals, including relistings under new ids.

## 🏗 Project structure

```
property-listings-entity-resolution/
├── src/property_listings_entity_resolution/
│   ├── models.py        # RawListing (pydantic), Listing, Comparison, GoldenRecord
│   ├── config.py        # Settings from PLER_* environment variables, validated
│   ├── generator.py     # seeded portal feeds (CSV/JSONL/XML) + truth.csv, with realistic mess
│   ├── ingest.py        # format readers → valid rows or quarantine entries
│   ├── normalise.py     # UK address parsing, postcodes, abbreviations
│   ├── blocking.py      # three blocking passes, incremental mode, block-size guard
│   ├── similarity.py    # Jaro-Winkler, comparison vectors
│   ├── matching.py      # Fellegi-Sunter, u sampling, EM, scoring, explanations
│   ├── clustering.py    # union-find, cannot-link, constrained re-clustering
│   ├── entities.py      # stable ids, merge/split lineage
│   ├── survivorship.py  # golden records with provenance
│   ├── warehouse.py     # DuckDB schema + migrations
│   ├── pipeline.py      # the daily run, one transaction, stage timings
│   ├── evaluate.py      # pairwise + B-cubed metrics, exact-key baseline
│   ├── report.py        # charts
│   └── cli.py           # pler generate | run | evaluate | demo
├── tests/               # 42 tests: unit, property-based, pipeline integration
├── docs/                # ARCHITECTURE.md + charts
└── data/                # generated feeds and warehouse land here (git-ignored)
```

## 🎯 Skills demonstrated

- **A pipeline built in layers:** bronze, silver and gold layers, quarantine, SCD2 change capture, idempotent reruns based on file hashes, a transaction around each run that rolls back on failure, versioned schema migrations, run metadata and lineage.
- **Entity resolution and master data management:** blocking design and measuring its recall, probabilistic record linkage learned without labels, a threshold chosen without peeking at the test data, constrained clustering, survivorship and provenance, and stable keys for downstream users.
- **Handling messy real-world data:** multiple formats, UK address quirks, missing and conflicting attributes, relisting under new ids, and late arrivals across portals.
- **Measuring results honestly:** a baseline alongside every result, two families of metrics, a separate validation and test seed, and a plain account of where the model still fails and why.
- **Engineering quality:** type hints throughout, Pydantic validation, vectorised NumPy for EM, Hypothesis property tests, and ruff for lint and formatting.

## 🧪 Running tests

```bash
ruff check . && ruff format --check .
pytest -q        # 42 passed
```

## 📄 License

MIT. The portals, agents and properties are fictional and every record is generated. No real addresses are looked up.

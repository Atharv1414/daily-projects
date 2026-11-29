# Architecture: Property Listings Entity Resolution

```mermaid
flowchart TB
    subgraph Run[run_day: one DuckDB transaction]
        A[ingest: hash check → parse → validate] --> B[normalise + row hash]
        B --> C{new or changed?}
        C -->|yes| D[close old SCD2 version, insert new]
        D --> E[blocking: full on first run or refit, else only pairs touching changes]
        E --> F[compare → agreement levels]
        F --> G{model fitted on at least half today's listings?}
        G -->|no| H[estimate u in-town + town globally, EM for m and prior, save]
        G -->|yes| I[load model]
        H & I --> J[score → match / review / non-match edges]
        J --> K[cluster all stored match edges with cannot-link]
        K --> L[reconcile ids with previous run: new / keep / merge / split]
        L --> M[survivorship → gold_property]
    end
```

## Tables

| Layer | Table | Notes |
|---|---|---|
| Control | `schema_version`, `ingest_file`, `run_log` | Migrations, file hashes for idempotency, per-run stats as JSON |
| Bronze | `bronze_listing`, `quarantine` | What arrived, and what was refused with the reason |
| Silver | `silver_listing` | Normalised listings with SCD2 `valid_from`, `valid_to` and `is_current` |
| Matching | `match_edge`, `model_param`, `model_meta` | Stored match and review edges, plus the fitted model |
| Entities | `entity_map` (SCD2), `entity_lineage` | Listing to property id over time, and merge and split events |
| Gold | `gold_property`, `gold_price_event` (view) | Golden records with provenance, and price changes using `QUALIFY lag()` |

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Matching model | Fellegi-Sunter with EM | A supervised classifier | There are no labels in production. The weights are explainable per field in bits, which a data steward can act on. The cost is EM's dependence on starting values, covered below. |
| u estimation | Random pairs **within the same town**, but the town field's u from country-wide pairs | Country-wide random pairs for every field | Candidates already share a town, so country-wide u made "same town" look like overwhelming evidence and EM called 99% of candidates matches (F1 0.908 on validation). Conditioning raised validation F1 to 0.955. Town itself has to use the country-wide figures, or a near-miss on the town name scores +14 bits; fixing that took it to 0.961. |
| EM starting point | m concentrated on full agreement, prior from exact-key agreement, prior capped at 0.5 | Uniform start | EM finds local optima, and the degenerate "everything matches" optimum is close to a uniform start. |
| Threshold | 14.0, chosen on validation seed 7 and reported on test seed 2025 | The best value on the reported data | The test-set best was 15.0 (F1 0.952 against 0.944). Reporting that would overstate accuracy. |
| Clustering | Union-find with cannot-link rules and greedy re-clustering of clusters that break them | Plain transitive closure, or correlation clustering | Transitive closure chains whole buildings together through one weak edge. Exact correlation clustering is NP-hard, and greedy-by-weight inside the affected components is cheap and local. |
| Blocking | Three passes that cover each other's blind spots | One postcode block | 8% of one feed has no postcode, and typos break postcode equality. The sorted-neighbourhood pass catches both, at the cost of some extra pairs. |
| Incremental matching | Compare only pairs that touch new or changed listings, and re-cluster all stored edges | Full rematch every day | Daily cost scales with change rather than history. Clustering stays global so a new listing can bridge two old entities, which is recorded as a merge. |
| Model refresh | Refit when listings have more than doubled since the last fit | Refit daily, or never | Day-one estimates come from 978 listings. Refitting on growth fixes that without making weights jump every night. |
| Stable ids | Reconcile with the previous mapping: the oldest id survives a merge, the largest part keeps the id after a split | Hash of member ids | Hash-based ids change whenever membership changes, which breaks every downstream join. |
| Storage | DuckDB | SQLite, or Parquet files | Analytical SQL (`QUALIFY`, window functions), transactions and a single file. Bulk inserts go through `executemany`. A production system would land Arrow batches instead. |

## Where it fails (from the error analysis)

Remaining false merges are mostly pairs on the same street and postcode where one side has a house **name** and the other a **number**, or a flat whose number is missing on one portal. Cannot-link can only fire when both sides state a number. EM's estimate of m for "house number agrees" is 0.1, which is implausible: its latent class looks more like "same street" than "same property". Fixes, in order of value:

1. Estimate m for identifying fields (number, unit, name) from pairs that agree exactly on postcode, street **and** number (a deterministic "anchor" set), and run EM only for the other fields, as Splink does with field-by-field training sessions.
2. Add a stronger negative level: "one side has a name, the other a number, and the other side's building has a name too".
3. Route review-band pairs (3–14 bits) to a human queue. Each pair's per-field explanation is already available from `matching.explain()`.

## Performance

On the test seed (8,000 homes, 14,815 current listings), runs 1–4 take 1.5–6.2 s. Run 5 refits and compares 267k pairs in 13.1 s. Comparing pairs in pure Python is the hot spot. Vectorising Jaro-Winkler, or moving comparisons into DuckDB with `jaro_winkler_similarity()`, would be the next step at a larger scale.

## Known limitations

- The generator is synthetic. Real portal data has more variety (new-build plot numbers, "Land at…", commercial lots).
- There is no review UI. Review-band edges are stored but not acted on.
- The model is refitted on all listings in memory, which is fine for tens of thousands but would need sampling for millions.

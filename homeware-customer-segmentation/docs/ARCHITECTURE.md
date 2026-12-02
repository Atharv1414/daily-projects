# Architecture and design notes

## Data flow

```
data_generator ──► raw order lines (20k rows, with duplicates, guests, returns, postage, tests)
                        │
                        ▼
                   cleaning ──► CleaningReport (every rule counted; raw = removed + sales + returns)
                   │       │
            sales lines   return lines
                   │       │
       ┌───────────┼───────┴─────────────┐
       ▼           ▼                     ▼
   basket.py     rfm.py               rfm.holdout_evaluation
   Apriori       R/F/M per customer   segments at cutoff ─► behaviour in next 90 days
   rules + tests quintile scores
       │         named segments ─► clustering.py (k-means on log RFM, ARI vs segments)
       │           │
       └─────┬─────┘
             ▼
         report.py ──► console summary, output/*.csv, output/summary.json, docs/figures/*.png
```

## Design decisions

| Decision | Why |
|---|---|
| Synthetic data with latent customer profiles and planted product affinities | The ground truth is known, so tests can check that the method recovers real affinities and ignores products with none. |
| Returns netted off monetary value, not dropped | A customer who returns half of what they buy is not worth their gross spend. |
| Guest checkouts excluded but their revenue reported | They cannot be segmented, but the gap (about £15.6k) should be visible to the business. |
| Quintile scores use `rank(method="first")` | Frequency is heavily tied (most customers have one order); without breaking ties, F would collapse to two or three scores. The cost is that tied customers can land in neighbouring scores. This is the usual approach and is stated in the README. |
| Segments from the standard 10-name R x F grid | It is the convention marketing teams already know. M is still scored and kept in `rfm_cell`. |
| Hold-out test | A segmentation is only useful if it predicts what customers do next. Segments built on data before the cutoff are scored on the following 90 days. |
| K-means on `log1p` + standardised RFM | RFM is right-skewed; without the log transform the clusters are driven by a few big spenders. k starts at 3 because k = 2 always wins on silhouette but only splits active from lapsed. |
| Hypergeometric test + Benjamini-Hochberg on every rule | With 100+ rules, some will look strong by chance. BH controls the false discovery rate. |
| Multi-item rules must beat their simpler sub-rules | `{A, B} -> C` is often significant only because `B -> C` is. A second hypergeometric test within baskets that already contain the best sub-antecedent (also BH-corrected) removes these. |
| Headless matplotlib (`Agg`) | Runs in CI with no display. |

## Data dictionary: raw order lines

| Column | Type | Description |
|---|---|---|
| `invoice_no` | string | Order number. Returns use the original number prefixed with `R`. |
| `invoice_date` | datetime | Order timestamp (UK time). |
| `customer_id` | string, nullable | Registered customer. Empty for guest checkout. |
| `stock_code` | string | Product code. `POST` = delivery charge, `TEST` = internal test line. |
| `description` | string | Product name. |
| `category` | string | Bedding, Bath, Kitchen, Dining, Lighting, Decor, Candles, Non-product. |
| `quantity` | int | Units. Negative on returns. |
| `unit_price` | float | Price per unit in GBP, including VAT. |
| `region` | string | Customer's UK region. |

## Data dictionary: `output/customer_segments.csv`

| Column | Description |
|---|---|
| `recency_days` | Days from the last order to the analysis date. |
| `frequency` | Distinct orders. |
| `monetary` | Net revenue (sales minus returns, floored at 0). |
| `r_score`, `f_score`, `m_score` | Quintile scores 1-5 (5 = best). |
| `rfm_cell` | The three scores, e.g. `545`. |
| `segment` | Named segment from the R x F grid. |
| `cluster` | K-means cluster, 1 = highest average monetary value. |

## Data dictionary: `output/association_rules.csv`

| Column | Description |
|---|---|
| `support` | Share of orders containing antecedent and consequent. |
| `confidence` | P(consequent given antecedent). |
| `lift` | Confidence divided by the consequent's base rate (1 = no association). |
| `leverage`, `conviction` | Further strength measures. |
| `improvement` | Confidence minus the best confidence of a simpler rule with the same consequent. |
| `p_value`, `q_value` | One-sided hypergeometric test, and its BH-adjusted value. |
| `significant` | `q_value < 0.05` and lift > 1. |
| `actionable` | Significant, and (for multi-item rules) significantly better than its simpler sub-rules. |

## Limitations

- **Synthetic data.** Results show what the method does. They are not findings about a real retailer.
- **Basket size.** Bigger orders contain more of everything, which inflates co-occurrence a little. The improvement test removes most of the effect but does not model basket size directly.
- **RFM is descriptive.** The hold-out shows segments rank future behaviour. It is not a causal estimate of what a campaign would achieve; that needs a randomised hold-out group in the campaign itself.
- **One hold-out window.** A rolling-origin backtest would give a range rather than a single number.

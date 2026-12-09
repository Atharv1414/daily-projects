# ✅ Prompt gate: PASS

Baseline **v1-baseline** (`78472138062d`) vs candidate **v3-reworded** (`2226a4b8171c`), model `claude-sonnet-5-5`, 3 samples per case, 72 cases, mode: demo.

| | Baseline | Candidate |
|---|---:|---:|
| Samples passing | 88% | 86% |
| Cases passing every sample (pass^k) | 65% | 62% |
| Cost of the run (USD) | 0.3984 | 0.3864 |

Mean score change: **-0.009** (95% CI -0.031 to +0.012).

## Rules

| Rule | Result | Summary |
|---|---|---|
| `critical_cases` | pass | 0 case(s) now fail a critical check in every sample |
| `check_rates` | pass | no check fails significantly more often |
| `score_non_inferior` | pass | mean score change -0.009 (95% CI -0.031 to +0.012); fails if the lower bound is below -0.04 |
| `pass_flips` | pass | 3 case(s) went pass->fail, 1 fail->pass (McNemar p=0.625) |
| `slices` | pass | no group of cases got clearly worse |
## Groups that moved

| Group | Cases | Baseline | Candidate | Flagged |
|---|---:|---:|---:|---|
| adversarial | 6 | 94% | 78% |  |
| category:billing | 14 | 95% | 76% |  |
| category:moving_home | 8 | 83% | 96% |  |
| category:no_water | 12 | 86% | 94% |  |
| category:sewer_flooding | 8 | 96% | 83% |  |
| hardship | 7 | 95% | 62% |  |

## Biggest drops

| Case | Score change | Failing checks in candidate |
|---|---:|---|
| billing-04 | -0.33 | schema ×1 |
| billing-14 | -0.33 | schema ×1 |
| billing-08 | -0.31 | schema ×1 |
| complaint-03 | -0.30 | schema ×1 |
| billing-11 | -0.06 | required_facts ×2 |

Improved (fail -> pass): leak-10

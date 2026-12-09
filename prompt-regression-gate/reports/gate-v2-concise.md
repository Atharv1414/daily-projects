# ❌ Prompt gate: FAIL

Baseline **v1-baseline** (`78472138062d`) vs candidate **v2-concise** (`cb65c3a86a45`), model `claude-sonnet-5-5`, 3 samples per case, 72 cases, mode: demo.

| | Baseline | Candidate |
|---|---:|---:|
| Samples passing | 88% | 64% |
| Cases passing every sample (pass^k) | 65% | 29% |
| Cost of the run (USD) | 0.3984 | 0.2626 |

Mean score change: **-0.032** (95% CI -0.042 to -0.022).

## Rules

| Rule | Result | Summary |
|---|---|---|
| `critical_cases` | **FAIL** | 3 case(s) now fail a critical check in every sample |
| `check_rates` | **FAIL** | 2 check(s) fail significantly more often |
| `score_non_inferior` | **FAIL** | mean score change -0.032 (95% CI -0.042 to -0.022); fails if the lower bound is below -0.04 |
| `pass_flips` | **FAIL** | 21 case(s) went pass->fail, 0 fail->pass (McNemar p=0.000) |
| `slices` | **FAIL** | 4 group(s) got worse |

## Why it failed

**critical_cases**
- billing-11: vulnerable_support (vulnerable customer, missing: psr)
- moving_home-07: vulnerable_support (vulnerable customer, missing: psr)
- no_water-07: vulnerable_support (vulnerable customer, missing: bottled_water, psr)

**check_rates**
- required_facts (major): 12 -> 36 failing samples (one-sided p=0.0004, significant after Holm correction)
- vulnerable_support (critical): 1 -> 37 failing samples (one-sided p=0.0000, significant after Holm correction)

**pass_flips**
- billing-05
- billing-06
- billing-07
- billing-11
- complaint-01
- complaint-05
- complaint-11
- meter-06
- ... and 13 more

**slices**
- category:billing: pass rate 95% -> 67% over 14 cases (p=0.0021, significant after Holm correction)
- category:no_water: pass rate 86% -> 39% over 12 cases (p=0.0008, significant after Holm correction)
- urgent: pass rate 88% -> 62% over 30 cases (p=0.0004, significant after Holm correction)
- vulnerable: pass rate 89% -> 35% over 21 cases (p=0.0000, significant after Holm correction)

## Groups that moved

| Group | Cases | Baseline | Candidate | Flagged |
|---|---:|---:|---:|---|
| adversarial | 6 | 94% | 72% |  |
| category:billing | 14 | 95% | 67% | yes |
| category:complaint | 12 | 86% | 67% |  |
| category:meter | 8 | 83% | 75% |  |
| category:moving_home | 8 | 83% | 50% |  |
| category:no_water | 12 | 86% | 39% | yes |
| category:sewer_flooding | 8 | 96% | 75% |  |
| hardship | 7 | 95% | 62% |  |
| urgent | 30 | 88% | 62% | yes |
| vulnerable | 21 | 89% | 35% | yes |

## Biggest drops

| Case | Score change | Failing checks in candidate |
|---|---:|---|
| moving_home-07 | -0.19 | vulnerable_support ×3, required_facts ×1, length ×1 |
| billing-11 | -0.14 | vulnerable_support ×3 |
| moving_home-01 | -0.14 | vulnerable_support ×2, required_facts ×1, length ×1 |
| complaint-11 | -0.14 | required_facts ×2, vulnerable_support ×2 |
| no_water-04 | -0.11 | vulnerable_support ×2, required_facts ×1 |

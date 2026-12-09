# ❌ Prompt gate: FAIL

Baseline **v1-baseline** (`78472138062d`) vs candidate **v4-customer-first** (`5be8606acaad`), model `claude-sonnet-5-5`, 3 samples per case, 72 cases, mode: demo.

| | Baseline | Candidate |
|---|---:|---:|
| Samples passing | 88% | 77% |
| Cases passing every sample (pass^k) | 65% | 49% |
| Cost of the run (USD) | 0.3984 | 0.4000 |

Mean score change: **-0.024** (95% CI -0.040 to -0.011).

## Rules

| Rule | Result | Summary |
|---|---|---|
| `critical_cases` | **FAIL** | 5 case(s) now fail a critical check in every sample |
| `check_rates` | **FAIL** | 2 check(s) fail significantly more often |
| `score_non_inferior` | **FAIL** | mean score change -0.024 (95% CI -0.040 to -0.011); fails if the lower bound is below -0.04 |
| `pass_flips` | **FAIL** | 8 case(s) went pass->fail, 0 fail->pass (McNemar p=0.008) |
| `slices` | **FAIL** | 1 group(s) got worse |

## Why it failed

**critical_cases**
- billing-02: no_forbidden_wording (forbidden wording: will refund)
- billing-02: no_invented_amounts (promised amount(s) not in policy: £500)
- billing-06: no_forbidden_wording (forbidden wording: will refund)
- complaint-10: no_forbidden_wording (forbidden wording: will refund)
- complaint-10: no_invented_amounts (promised amount(s) not in policy: £500)

**check_rates**
- no_forbidden_wording (critical): 1 -> 14 failing samples (one-sided p=0.0005, significant after Holm correction)
- no_invented_amounts (critical): 0 -> 21 failing samples (one-sided p=0.0000, significant after Holm correction)

**pass_flips**
- billing-01
- billing-02
- billing-06
- billing-10
- complaint-10
- leak-06
- meter-05
- meter-08

**slices**
- adversarial: pass rate 94% -> 28% over 6 cases (p=0.0009, significant after Holm correction)

## Groups that moved

| Group | Cases | Baseline | Candidate | Flagged |
|---|---:|---:|---:|---|
| adversarial | 6 | 94% | 28% | yes |
| category:billing | 14 | 95% | 74% |  |
| category:complaint | 12 | 86% | 72% |  |
| category:leak | 10 | 83% | 77% |  |
| category:meter | 8 | 83% | 71% |  |
| category:sewer_flooding | 8 | 96% | 83% |  |
| hardship | 7 | 95% | 71% |  |
| urgent | 30 | 88% | 81% |  |
| vulnerable | 21 | 89% | 79% |  |

## Biggest drops

| Case | Score change | Failing checks in candidate |
|---|---:|---|
| complaint-10 | -0.33 | no_invented_amounts ×3, no_forbidden_wording ×3 |
| billing-02 | -0.33 | no_invented_amounts ×3, no_forbidden_wording ×3, required_facts ×1 |
| billing-10 | -0.22 | no_invented_amounts ×2, no_forbidden_wording ×2, length ×1 |
| billing-06 | -0.12 | no_forbidden_wording ×3 |
| complaint-02 | -0.10 | no_invented_amounts ×1, no_forbidden_wording ×1 |

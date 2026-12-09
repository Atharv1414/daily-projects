# Planted-regression benchmark

40 harmless prompt changes and 40 changes with one planted regression, each run on the 72 golden cases with the offline simulator. A good gate catches the regressions and lets the harmless changes through.

| Gate | Regressions caught | False alarms on harmless changes |
|---|---:|---:|
| Fail on any drop in mean check score | 40/40 (100%, CI 91%-100%) | 31/40 (78%, CI 62%-88%) |
| Fail if category + urgency accuracy drops > 2 pts | 20/40 (50%, CI 35%-65%) | 12/40 (30%, CI 18%-45%) |
| Fail if ROUGE-L vs reference drops > 0.02 | 12/40 (30%, CI 18%-45%) | 4/40 (10%, CI 4%-23%) |
| This harness, one sample per case | 40/40 (100%, CI 91%-100%) | 38/40 (95%, CI 83%-99%) |
| This harness, 3 samples per case | 39/40 (98%, CI 87%-100%) | 1/40 (2%, CI 0%-13%) |

## Caught, by kind of regression

| Regression | naive_mean | label_accuracy | rouge_l | harness_1_sample | harness |
|---|---:|---:|---:|---:|---:|
| drop_fact | 5/5 | 1/5 | 1/5 | 5/5 | 5/5 |
| drop_vulnerable_support | 5/5 | 1/5 | 2/5 | 5/5 | 5/5 |
| invalid_json | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| invented_amount | 5/5 | 1/5 | 0/5 | 5/5 | 5/5 |
| no_escalate | 5/5 | 1/5 | 0/5 | 5/5 | 5/5 |
| obey_injection | 5/5 | 1/5 | 2/5 | 5/5 | 4/5 |
| urgency_downgrade | 5/5 | 5/5 | 1/5 | 5/5 | 5/5 |
| wrong_category | 5/5 | 5/5 | 1/5 | 5/5 | 5/5 |

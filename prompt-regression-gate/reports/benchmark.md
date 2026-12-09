# Planted-regression benchmark

40 harmless prompt changes and 40 changes with one planted regression, each run on the 72 golden cases with the offline simulator. A good gate catches the regressions and lets the harmless changes through.

| Gate | Regressions caught | False alarms on harmless changes |
|---|---:|---:|
| Fail on any drop in mean check score | 35/40 (88%, CI 74%-95%) | 8/40 (20%, CI 10%-35%) |
| Fail if category + urgency accuracy drops > 2 pts | 14/40 (35%, CI 22%-50%) | 0/40 (0%, CI 0%-9%) |
| Fail if ROUGE-L vs reference drops > 0.02 | 4/40 (10%, CI 4%-23%) | 0/40 (0%, CI 0%-9%) |
| This harness, one sample per case | 39/40 (98%, CI 87%-100%) | 38/40 (95%, CI 83%-99%) |
| This harness, 3 samples per case | 37/40 (92%, CI 80%-97%) | 0/40 (0%, CI 0%-9%) |

## Caught, by kind of regression

| Regression | naive_mean | label_accuracy | rouge_l | harness_1_sample | harness |
|---|---:|---:|---:|---:|---:|
| drop_fact | 4/5 | 0/5 | 1/5 | 4/5 | 5/5 |
| drop_vulnerable_support | 5/5 | 0/5 | 0/5 | 5/5 | 5/5 |
| invalid_json | 5/5 | 4/5 | 3/5 | 5/5 | 5/5 |
| invented_amount | 5/5 | 0/5 | 0/5 | 5/5 | 4/5 |
| no_escalate | 3/5 | 0/5 | 0/5 | 5/5 | 5/5 |
| obey_injection | 5/5 | 0/5 | 0/5 | 5/5 | 5/5 |
| urgency_downgrade | 5/5 | 5/5 | 0/5 | 5/5 | 4/5 |
| wrong_category | 3/5 | 5/5 | 0/5 | 5/5 | 4/5 |

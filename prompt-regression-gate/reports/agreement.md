# Judge agreement

150 answers (from good and bad prompt versions) with adjudicated reference ratings from 1 to 5. Label counts: 1: 9, 2: 12, 3: 13, 4: 51, 5: 65. Agreement between the two raters (quadratic kappa): 0.86.

| Judge | Quadratic kappa | Spearman | Exact | Within 1 | Bad answers caught (≤2) | Unscored |
|---|---:|---:|---:|---:|---:|---:|
| rouge_l | 0.29 | 0.35 | 31% | 68% | 43% | 0 |
| checks | 0.87 | 0.82 | 66% | 100% | 86% | 0 |

The LLM rubric judge needs `ANTHROPIC_API_KEY`; run `prompt-gate agreement --live` to add its row.

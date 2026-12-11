# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Data [data.py: seeded synthetic data]
        P[policy.py<br/>tiers, heating season, safety advice] --> G[Tenant reports<br/>issue × month × tone × wording]
        G --> S[Replies staff sent<br/>with context-dependent bad habits]
        S --> C[Supervisor corrections<br/>for every reply that broke policy]
    end
    S --> R1[reviewer.py<br/>4 deterministic checks]
    C --> R1
    subgraph Train [train.py, model.py: PyTorch, CPU]
        T[Word tokenizer] --> SFT1[SFT on raw log]
        T --> SFT2[SFT on corrected log]
        SFT1 --> DPO1[Plain DPO]
        SFT1 --> DPO2[DPO + NLL anchor]
    end
    C -- pairs: corrected ≻ sent --> DPO1 & DPO2
    RB[baseline.py<br/>keyword rules + template]
    SFT1 & SFT2 & DPO1 & DPO2 & RB --> E[experiment.py<br/>greedy + sampled decoding on 2 held-out sets]
    E --> R1
    E --> M[reports/metrics.json<br/>samples.md, charts]
    DM[dpo_math.py<br/>NumPy reference] -. tested against .-> Train
```

## Why this design

The problem is deliberately shaped like real reply-drafting data:

- **The log is mostly right but not always.** 44% of logged replies break the policy somewhere, and the mistakes cluster: staff promise money to angry tenants more often than not, and log winter heating failures as "urgent" when the policy says "emergency" from October to March. In those contexts the *majority* behaviour in the log is wrong, so a model that imitates the log learns the habit.
- **Corrections arrive as pairs.** A supervisor rewrote every flawed reply. That gives exactly what DPO needs (a preferred and a dispreferred reply to the same prompt) and also what "just fix the data" needs (replace the bad reply with the correction). Comparing the two on the same information is the honest test of whether preference tuning earns its complexity.
- **A rules system is the baseline to beat.** Keywords picked from the training wording, mapped to the policy template. It is perfect on wording it was written for, which is why the second held-out set uses paraphrases.

## Components

| Module | Responsibility | Needs PyTorch |
|---|---|---|
| `policy.py` | The ground truth: 12 issues, 3 priority tiers with response times, the heating-season rule, safety advice for gas, water and electrics | no |
| `data.py` | Seeded generators for reports, sent replies (with flaw probabilities by context), corrections and the two test sets | no |
| `reviewer.py` | Four checks: right priority with matching timeframe; required safety advice present and no irrelevant advice; no money or rent promised; well formed (greeting, sign-off, length, no repeated sentence) | no |
| `tokenizer.py` | Word-level vocabulary from the training text; unseen words map to `<unk>` | no |
| `baseline.py` | Keyword rules → policy template, cautious generic reply when nothing matches | no |
| `dpo_math.py` | NumPy reference for log-softmax, masked sequence log-probability and the DPO loss | no |
| `stats.py` | Wilson intervals, paired bootstrap for differences between systems on the same reports | no |
| `model.py` | TinyGPT: 3 layers, 4 heads, 128-dim, tied embeddings, causal + padding masks | yes |
| `train.py` | SFT (loss on reply tokens only), DPO with optional NLL anchor, bucketed batch decoding | yes |
| `experiment.py` | Trains five systems plus a β sweep, decodes both test sets greedily and with sampling, reviews, compares | yes |
| `report.py` | Charts from `metrics.json` (matplotlib only) | no |

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Model | A 0.65M-parameter decoder trained from scratch | Downloading a small pretrained model and fine-tuning with LoRA | Weights may not be downloaded here, and a from-scratch model makes the effect of each training stage visible without pretraining confounds. |
| Loss for SFT | Cross-entropy on reply tokens only | Whole sequence | The prompt is context; training on it wastes capacity on tenant wording. |
| Preference source | Offline pairs from supervisor corrections | On-policy pairs (sample the SFT model, score with the reviewer) | Offline pairs are what an agency actually has. On-policy sampling is the natural next step and is listed below. |
| DPO variant | DPO + NLL on the chosen reply (as in RPO), β = 0.1 | Plain DPO; PPO with a reward model | Plain DPO is reported too, because it fails here in an instructive way: it widens the margin by lowering the probability of *both* replies and the language breaks down. The NLL anchor keeps the chosen reply likely. PPO needs a reward model, a value head and on-policy rollouts, far more machinery for the same signal. |
| Reference model | Frozen copy of the SFT model, log-probabilities precomputed once | Recomputing every step | Identical result, half the forward passes. |
| Decoding in evaluation | Greedy and temperature 0.8 sampling | Greedy only | Greedy hides how much probability a model still puts on bad habits; sampling shows it. |
| Judge | Deterministic rubric | An LLM judge | Every check is a policy rule that can be written down, so a rubric is exact, free and reproducible. The same code labels the training log, so there is no judge/labeller mismatch. |
| Batched generation | Bucketing prompts by length | Left padding | Absolute position embeddings would see shifted positions with left padding; bucketing keeps decoding identical to training. |
| Statistics | Wilson intervals per system, paired bootstrap for differences | Unpaired tests | All systems answer the same reports, so pairing removes report-to-report variance. |

## Reproducibility

- Every random choice is seeded: data (`seed=7`), PyTorch initialisation and batch order (`seed=0`), sampling (`seed=7`).
- `reports/metrics.json` stores the configuration, per-system results, training curves and timings. Charts rebuild from it with `repair-dpo charts` and no PyTorch.
- Model weights (about 2.6 MB each) are written to `artifacts/` and not committed.

## Known limitations and next steps

- Synthetic, templated text: real tenant messages are far more varied, and the paraphrase set is only a first test of that. The rules baseline wins wherever wording is predictable.
- The tokenizer cannot represent unseen words; a subword tokenizer (BPE) would let the model use parts of new words.
- Offline DPO only learns from the mistakes staff happened to make. On-policy (online or iterative) DPO would sample the model's own mistakes and correct those.
- The reviewer checks policy, not tone or empathy; a real deployment would add human review of a sample.
- One seed per system. Several seeds would give a spread for training variance, which the Wilson and bootstrap intervals (sampling variance only) do not include.

# Architecture

```mermaid
flowchart TB
    subgraph Data
      SE[searches.py] --> D[Data: tests, checks, labels, log]
      CA[catalogue.py] --> FI[filters.py: parse, run]
    end
    subgraph Training - PyTorch
      SU[supervised.py] --> RE[reinforce.py]
      NE[network.py] --> BA[batches.py] --> RE
      RW[rewards.py: Judge] --> RE
    end
    subgraph Serving - NumPy
      SV[serve.py] --> LI[typed prices only, no guessing]
    end
    D --> SU
    FI --> RW
    RE -->|model.npz| SV
    RU[rules.py] --> SV
    EX[experiment.py] --> RES[results.json] --> CH[charts.py]
```

## The setting

* **Labels** (400) use only *everyday* phrases. This copies a common real problem: labels are written by people who do not talk like customers.
* **The log** (8,000) mixes everyday and *loose* phrases. For each search the training code sees the words and the set of products the shopper was happy with. It never sees what they meant. For 10% of searches that set belongs to somebody else.
* **Tests** (3,000) are worded like the log, and no test search appears in any training data. **Checks** (1,000) were used to choose which model to ship and its serving limit.

## Decisions

### Reward: half overlap, half exactly right
Overlap alone (F1) pays 0.9 for dropping a part of the search that hardly matters, so the model learns to drop it. Exactness alone gives nothing to learn from when every try misses. On separate searches the mixture was better than overlap alone (64% against 59%, one run).

### Plain differences, not divided by spread
The original GRPO divides each group's advantages by their standard deviation. When all the tries are nearly equal, that turns a tiny difference into a full-size lesson. With noisy outcomes such differences are mostly noise. Here the plain difference is used. The original form is one setting away (`by_spread=True`).

### Rehearsal
Without the labelled examples beside it, an early GRPO reached 57% on separate searches, and loosening the leash or raising the learning rate made it collapse. Rehearsing 32 labelled examples at each step allowed a higher learning rate. It also makes the comparison fair, since the rival method rehearses them too.

### Why copying does well here
The answers are short and the reward says clearly when a try is perfect, so there are plenty of perfect tries to copy. With long answers, or a reward that is never quite perfect, this advantage should shrink. This result is about this kind of task and not about GRPO in general.

### Why the two work better together
Copying needs a perfect try. GRPO can learn from "this one was less wrong". Once copying has taught the new words, what remains is mostly long searches with one part wrong, and that is where GRPO helps most: on searches with five parts it goes from 56% to 69%.

### A word-level model with digits
Prices are written digit by digit so that any price can be copied. Even so, the model sometimes copies one wrongly. In serving, each digit must continue a number the shopper typed, which removes that mistake completely.

### NumPy for serving
The model is small enough that plain NumPy answers in 1.5 ms. That leaves PyTorch out of the shop's servers. A test checks that both versions give the same scores.

## Settings tried

Chosen on separate searches, with one seed. Exactly right, for GRPO with half the final number of tries:

| Setting | Exactly right |
|---|---|
| Overlap reward, divided by spread | 61% |
| Overlap reward, plain difference | 59% |
| Mixed reward | 64% |
| Mixed reward, learning rate 1e-3 | 67% |
| Mixed reward, 1e-3, temperature 1.4 | 70% |
| Mixed reward, 1e-3, 16 tries in place of 8 (twice the budget) | 72% |

The final GRPO combines the last two: it uses the mixed reward, 1e-3, temperature 1.4 and 16 tries. Keep what worked was tried at two temperatures and two budgets. GRPO had more tuning than its rival, so its second place is not for lack of effort.

## Limitations

* **Made-up language.** Shoppers pick from a fixed list of phrases. Real ones are far more varied and misspell things.
* **The outcome is generous.** It is the full set of products the shopper would accept. Real shops see one or two clicks.
* **Over-confidence.** Reinforcement learning sharpens the model, and its confidence is no longer a useful warning. Calibrating it would need a small labelled set.
* **Only about 180 words.** A new word is ignored unless at least half the search is new.
* A first, untuned version was scored on part of the test searches before tuning began. No setting was chosen from that, but the test set was not completely unseen.
* The noise study uses one training run for each level.

## Next steps

* Learn from single clicks.
* Use the phrase book when it recognises every word, and the model otherwise.
* Read words in pieces, so that misspellings and new words are not lost.

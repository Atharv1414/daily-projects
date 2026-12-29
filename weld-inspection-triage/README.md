# 🔧 Weld Inspection Triage

Two decisions, one model, 120,000 welds. **Which welds should be X-rayed to train on** — a radiograph costs £45, so the labelling budget is the project — and **which welds should be X-rayed in production**, with a promise about how many defects get past that holds rather than one that merely looked right on a validation set.

Picking the right welds to label reached the same model quality as random sampling with **56% fewer radiographs** (1,130 against 2,600, about £66,000 of inspector time). In production, promising that at most 10% of defective welds go out unchecked costs **73.5% inspection**, and it delivered 8.2% on welds laid after the training period. Pellhurst Fabrication is invented; the engineering is not.

## 🏛 Architecture

```mermaid
flowchart LR
    S[Weld log: process data<br/>per weld, labels unknown] --> F[Features<br/>no label may reach them]
    F --> P{Split by batch<br/>and by time}
    P -->|train| A[Active learning<br/>which welds to X-ray]
    A --> M[Gradient boosted model]
    P -->|calibration| C[Conformal risk control<br/>bound the miss rate]
    M --> C
    C --> T[Threshold with a promise]
    P -->|future| E[Evaluation: lift, calibration,<br/>bootstrap intervals, cost]
    T --> E
    E --> D[Drift checks: PSI, KS,<br/>does the promise still hold?]
```

Method, decisions and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, NumPy, pandas, scikit-learn (histogram gradient boosting), matplotlib: active learning with six query strategies, conformal risk control (RCPS) with Wilson and Hoeffding bounds, Mondrian group-conditional thresholds, leakage-safe splits, paired bootstrap, PSI/KS drift checks; 97 tests

## 🧩 The problem

Pellhurst Fabrication welds structural steel frames on six robotic cells. Every weld leaves process data — current, voltage, wire feed, travel speed, gas flow, interpass temperature — and the only way to know whether a weld is sound is a radiograph, which costs £45 and takes an inspector's time. Around 4.5% of welds are defective, and one that gets past costs about £850 in cutting out and rebuilding at the next stage.

Two questions follow, and they are usually answered badly:

1. **Training.** The shop can inspect a few thousand welds, not a hundred thousand. Which ones? Buying labels at random is the honest default and wastes most of the budget on welds the model already understands.
2. **Production.** A quality manager will not sign off "the model scored 0.75 AUC". They will sign off "at most one defect in ten goes out unchecked" — and a threshold tuned on a validation set gives an *estimate* of that, which is optimistic exactly when the validation set is small.

## ✨ Features

- **Six labelling strategies compared** on the same budget, batch size, model and three seeds: random, uncertainty, most-likely-defective, query-by-committee, k-centre diversity, and uncertainty thinned by diversity. Each written out, because the differences between them are the point.
- **Conformal risk control** for the production threshold: the laziest threshold whose *bounded* miss rate still meets the limit, with the bound holding at 95% confidence over the calibration draw. Wilson by default, Hoeffding for comparison.
- **Mondrian (group-conditional) control** by joint thickness, because a marginal promise can be met while one group is missed far more often than the limit.
- **A price list for promises:** what 2%, 5%, 10%, 20% and 30% miss rates each cost in inspection load and in pounds.
- **Leakage-safe splits:** by batch (sixty welds share an operator, a machine and a wire reel) and by time (the test set is the future, including after a supplier change).
- **Honest evaluation:** average precision with bootstrap intervals, a paired bootstrap against the rule the shop uses today, calibration by equal-count bins, and the share of defects caught for a given inspection budget.
- **Drift checks and three attempts to break the guarantee**, with the result reported either way.
- **Everything from one seed.** `pip install -e .` and the full report runs in about three minutes on a laptop, no downloads and no GPU.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
weld-triage data        # the shop, its defect rate and the splits
weld-triage model       # the model against a linear baseline and the shop's rule
weld-triage inspect     # thresholds with a promise, and what each promise costs
weld-triage drift       # what the new wire supplier did, and whether the promise held
weld-triage labels      # the labelling experiment (about two minutes)
weld-triage report      # all of it, with charts and metrics.json under docs/
```

## 📊 Key insights

All numbers below are from `weld-triage report` on 120,000 welds: 65,156 for training, 28,074 for calibration and 26,770 laid *after* the training period, 5.2% of them defective.

### The model is worth having, and the shop's rule is not

```text
  model                    avg precision        95% interval   ROC AUC  defects at 10%   at 25%
  heat input rule                  0.075      [0.066, 0.085]     0.510          17.3%    30.2%
  logistic regression              0.145      [0.132, 0.162]     0.712          31.3%    54.0%
  gradient boosting                0.214      [0.192, 0.240]     0.750          38.5%    59.5%
```

The welding procedure's fixed heat-input window — what the shop flags on today — is **no better than chance at ranking welds** (ROC AUC 0.510), because the right heat input depends on how thick the joint is. Gradient boosting beats it by 0.139 average precision, with a 95% paired bootstrap interval of 0.120 to 0.159, and finds 38.5% of all defects in the 10% of welds it is most suspicious of — four times the defect rate of inspecting at random. Its probabilities are also usable as probabilities: Brier 0.0455, expected calibration error 0.0056.

![Defects found for inspection effort spent](docs/capture_curve.png)

### Choosing which welds to X-ray: 56% fewer labels for the same model

Each strategy was given 2,600 radiographs, in batches of 400, averaged over three seeds. The target is what random sampling reaches with the whole budget (0.103 average precision).

| Strategy | Average precision at 2,600 | Spread over seeds | Defects bought | Labels to match random's full budget |
|---|---:|---:|---:|---:|
| **query-by-committee** | **0.156** | 0.004 | 374 | 1,400 |
| uncertainty + diversity | 0.155 | 0.009 | 346 | **1,133** |
| uncertainty | 0.153 | 0.004 | 376 | 1,400 |
| most likely defective | 0.150 | 0.002 | 367 | 1,667 |
| k-centre diversity | 0.122 | 0.006 | 145 | 1,533 |
| random | 0.103 | 0.009 | 110 | — |

![What a label is worth](docs/label_efficiency.png)

- **Any model-driven strategy is worth about 50% of the budget.** Uncertainty thinned by diversity matched random sampling's full-budget model with 1,133 radiographs: 1,467 fewer, about **£66,000** of inspector time, or the same money spent on a model half as uncertain again.
- **Buying defects is not the same as buying information.** "Most likely defective" bought 367 defects against random's 110 and still finished behind uncertainty sampling — a quality manager's instinct, beaten by a strategy that deliberately buys welds it cannot call either way.
- **Diversity alone is the weakest of the model-driven strategies** (0.122) but still clearly beats random, which is the useful finding: most of the gain is in *not sampling uniformly*, and the rest is in listening to the model.
- **Spread over seeds is small** (±0.01 at most), so the ordering is not three lucky runs.

### What a promise costs

```text
  promise                 threshold   inspected    missed  defects out         cost
  miss at most    2%         0.0122      92.3%     1.93%           27    £1,134,360
  miss at most    5%         0.0156      83.1%     4.29%           60    £1,051,575
  miss at most   10%         0.0191      73.5%     8.16%          114      £981,915
  miss at most   20%         0.0273      54.2%    16.25%          227      £845,495
  miss at most   30%         0.0346      42.0%    24.19%          338      £792,695
```

![How much inspection a promise costs](docs/miss_rate_tradeoff.png)

- **The curve is the deliverable.** Going from "almost nothing gets past" (2%) to "one in ten gets past" (10%) takes inspection from 92% of welds to 73%; accepting one in five takes it to 54%. That is a conversation a quality manager and a finance director can have, and it is not available from a model score.
- **The guarantee is not free, and the bill is visible.** The cheapest policy in hindsight inspects 31% of welds, lets 34% of defects through and costs £777,270. The 10% promise costs £981,915. The difference — about **£205,000 a year** — is what the promise costs, and the shop can now decide whether it is worth it rather than discovering it later.
- **Against the alternatives:** inspecting everything costs £1,204,650; inspecting a random quarter costs £1,176,840 and still lets three defects in four through. Risk-controlled inspection is £222,735 cheaper than inspecting everything *and* catches 92% of defects.
- **The controlled threshold is more cautious than the tuned one, on purpose.** The naive threshold, picked where the measured miss rate just met 10%, delivered 9.88% on the future — inside the limit by luck, with nothing between it and the edge. The controlled threshold, which prices in the uncertainty of a calibration set holding 1,200 defects, inspected 3.8 points more welds and delivered 8.16%.

### Who the average was hiding

```text
  band                 welds  defects  missed (one)  missed (per group)  inspected (per group)
  medium (8-16mm)     16,683      728       10.58%             10.30%                 70.2%
  thick (16mm+)        1,993       76        2.63%              0.00%                 93.0%
  thin (<8mm)          8,094      593        5.90%              5.90%                 80.3%
```

![Group miss rates](docs/group_miss_rates.png)

One threshold for the whole shop met its 10% promise overall (8.16%) while missing **10.58%** of defects in medium joints — the group that carries half the volume. Calibrating within each group fixes that for the price of 1.5 points more inspection. The thick-joint band is the opposite case: it is already inspected at 93%, and its own threshold inspects a little more for no measurable gain.

### The month the process changed — and three attempts to break the promise

![The month the process changed](docs/drift.png)

A new wire supplier arrives in month 13. The defect rate goes from 4.23% to 5.16%, and the detectors see it: wire feed shifts with PSI 0.136 and KS 0.151, voltage follows.

The interesting part is what it did to the guarantee: **nothing**. Three attempts to break it, all reported as they came out:

| Attempt | Promise | Delivered |
|---|---|---|
| Threshold calibrated before the change, used after it | 10% | 7.27% |
| The same, with the wire reel's supplier not recorded at all | 10% | 7.27% overall, 7.54% on thin joints |
| Calibrated on the cells that weld well, used on the worst cell | 10% | 7.16% (and 23.76% against a 30% promise) |

The promise held every time, for a reason worth stating: this drift moves the *inputs*, and the model reads those inputs, so its scores move with them. A threshold inspecting 70% of welds also has a great deal of slack. The failure mode that would break it is a change in what the process data *means* — a new defect mechanism invisible to the sensors — which no amount of recalibration on old labels can catch. That is why the recalibration path exists and is tested, rather than being presented as unnecessary.

### The check that found nothing

Splitting welds away from their own batch is supposed to stop a model memorising the batch instead of learning the process. Measured here, it made no difference: lift over random inspection was 4.10× on the honest split against 3.82× on a random one, so the careless split was, if anything, *harder*. The reason is that batch siblings share their process settings but their defects are drawn independently, so there is little to memorise. The split is kept because it is still the correct way to judge a model that will be used on next month's welds — but the inflation it was guarding against is not there, and saying otherwise would be inventing a result.

## 🏗 Project structure

```text
weld-inspection-triage/
├── src/weld_inspection_triage/
│   ├── config.py        # every setting, including what things cost
│   ├── data.py          # the shop floor: process physics, defects, drift, sensor faults
│   ├── features.py      # design matrix, with label columns named rather than dropped
│   ├── splits.py        # by batch and by time, plus the naive split for comparison
│   ├── models.py        # gradient boosting, a linear baseline, the shop's rule, a committee
│   ├── active.py        # six query strategies and the labelling experiment
│   ├── conformal.py     # risk control, bounds, Mondrian thresholds
│   ├── evaluation.py    # scores, bootstrap intervals, calibration
│   ├── costs.py         # pounds: inspections, escapes, policy comparison
│   ├── drift.py         # PSI, KS, materiality
│   ├── pipeline.py      # the experiments
│   ├── charts.py        # the figures above
│   └── cli.py           # weld-triage
├── tests/               # 97 tests, including property-based ones on the bounds
└── docs/                # charts and metrics.json from the last run
```

## 🎯 Skills demonstrated

- **Decision-making, not scoring.** The model is a means; the deliverables are a labelling policy and an inspection threshold with a stated guarantee, both priced in pounds.
- **Conformal risk control implemented from the paper**, with the bound chosen deliberately (Wilson over Hoeffding, and a test showing why), the monotonicity argument that makes a single pass valid, and group-conditional calibration where the marginal promise hides a group.
- **Active learning that is actually compared**: six strategies, equal budgets, three seeds, a target defined as "what the lazy option achieves", and the result that the quality manager's instinct loses.
- **Leakage-safe evaluation**: grouped and temporal splits, base-rate-adjusted comparison across splits, bootstrap and paired bootstrap intervals, calibration beside discrimination.
- **Honest reporting**: a baseline that wins where it should, a check that found nothing, a guarantee that could not be broken in three tries, and the reason in each case.
- **Engineering judgement in the numerical work**: a pairwise-distance routine rewritten as a matrix multiply after the readable version tried to allocate six billion floats, and a data generator whose first version had no signal in it at all because the heat-input formula was out by a factor of sixty.

## 🧪 Running tests

```bash
pytest -q          # 97 tests, about 90 seconds
ruff check . && ruff format --check .
```

The suite covers the bounds (including property-based tests that they are always above the estimate they bound and always a probability), every query strategy against an empty pool and an exhausted pool, the monotonicity the threshold search relies on, feature leakage, split disjointness, cost arithmetic at both extremes, and the CLI end to end — including that the committed charts stay under 400 KB.

## 📄 License

MIT. Pellhurst Fabrication, its welders and its wire suppliers are invented.

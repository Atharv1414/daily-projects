# Architecture

## What this is

A library and one command. There is no service and no database: the deliverables are a labelling
policy and an inspection threshold, both of which are decisions, and both of which have to be
defensible to somebody who signs off on quality.

```mermaid
flowchart TB
    subgraph generate [data]
        G[generate_welds<br/>process physics, defects, drift,<br/>sensor dropouts and stuck channels]
    end
    subgraph prepare [preparation]
        F[FeatureBuilder<br/>medians and categories from training rows only]
        S[temporal_split<br/>future test set, calibration held out by batch]
    end
    subgraph decide [the two decisions]
        A[active.py<br/>which welds to X-ray to learn from]
        C[conformal.py<br/>which welds to X-ray in production]
    end
    subgraph judge [judgement]
        E[evaluation.py<br/>lift, intervals, calibration]
        K[costs.py<br/>pounds per policy]
        D[drift.py<br/>PSI, KS, does the promise hold?]
    end
    G --> F --> S --> A & C --> E & K & D
```

Layer order: `config` → `data` → `features`, `splits` → `models` → `active`, `conformal` →
`evaluation`, `costs`, `drift` → `pipeline` → `charts`, `cli`. Nothing below knows about anything
above it, and every experiment in `pipeline` returns plain data, so the tests exercise the same
code path the CLI prints from.

## Key decisions

### Two decisions, one model, kept apart

Everything a model does here is produce a probability per weld. What is done with that probability
— a budget, a threshold, a guarantee — lives in separate modules. That separation is what makes
the comparisons fair: the shop's heat-input rule, a logistic regression and gradient boosting all
go through the same thresholding and the same cost model, so a difference in the table is a
difference in the scores and not in how they were used.

### Conformal risk control, not a tuned threshold

The production question is "how many defects will go out unchecked?", and a threshold tuned where
the measured miss rate just meets the target answers it with an estimate. The estimate is
optimistic exactly when the calibration set is small, which is when people lean on it hardest.

Risk control (Bates, Angelopoulos and co-authors' RCPS) answers it with a bound instead. For every
candidate threshold, the empirical miss rate on a held-out calibration set is turned into an upper
confidence bound, and the chosen threshold is the largest — the laziest, inspecting the fewest
welds — whose bound still clears the limit. The promise then holds with probability 1 − δ over the
calibration draw, under exchangeability.

Three implementation points worth stating:

- **The risk is monotone in the threshold.** Raising it can only let more defects through, which
  is why a single ordered pass over a grid of candidates finds the laziest safe threshold and can
  stop at the first failure. There is a test that walks the grid and asserts the monotonicity the
  search depends on.
- **Wilson over Hoeffding.** The calibration set holds about 1,200 defects, not tens of thousands,
  and Hoeffding's bound on so few would force an inspection load nobody would sign. Wilson is
  tighter for small, skewed proportions and is still a bound; Hoeffding is kept, exposed and
  tested so the choice can be checked rather than taken on trust.
- **It refuses to promise what it cannot.** With no defects in calibration, or with a limit no
  threshold can meet, it returns "inspect everything" rather than a threshold with a bound of 1.0
  dressed up as a guarantee.

Rejected: **split conformal prediction sets.** Prediction sets are the usual conformal tool and
are the wrong shape here — "this weld's label set is {sound, defective}" tells an inspection
planner nothing. The quantity under control has to be the false negative rate among defects, which
is a risk, not a coverage event.

### Group-conditional (Mondrian) thresholds

A marginal promise is an average, and averages hide groups. Measured here, one threshold for the
whole shop met its 10% promise overall while missing 10.58% of defects in medium-thickness joints
— half the volume. Calibrating within each thickness band fixes it for 1.5 points more inspection.

Groups with fewer than forty defects in calibration fall back to the marginal threshold, because a
promise made on nine welds is not a promise. That rule is explicit and tested.

### Active learning compared properly, or not at all

Six strategies, each written out rather than imported, because what separates them is the point:
uncertainty buys welds the model cannot call, diversity buys welds unlike anything labelled, and
"most likely defective" buys the welds a quality manager would ask for. The comparison fixes
everything else — budget, batch size, model, seeds — and every strategy's first batch is random,
so the comparison is about the strategy rather than about who got the better opening.

The target is defined as *what random sampling achieves with the whole budget*, because the shop's
question is "how many fewer radiographs for the same model?", not "how much better at full
budget?". Three seeds, with the spread reported beside each result, because a single run of an
active-learning experiment is a story rather than a measurement.

Two engineering notes:

- **k-centre greedy, done arithmetically.** The readable version of pairwise distances —
  broadcasting a subtraction — tried to allocate 70,000 × 2,048 × 41 floats and took the process
  down. Expanding |a−b|² into |a|² + |b|² − 2ab makes it one matrix multiply, and the batch is
  then built by keeping a running minimum distance rather than recomputing.
- **Candidates are sampled.** Each distance-based round considers 8,000 pool welds rather than all
  70,000. Every extra candidate is a row in that multiply, and the sample picks the same welds in
  practice.

### Leakage-safe splits, and the inflation that was not there

Splits are by time first — the test set is welds laid after the training period, including after
the wire supplier changed — and the calibration set is held out by *batch*, so the conformal
threshold is calibrated on welds whose siblings the model has never seen.

The batch split was put in to stop a model memorising a batch instead of learning the process.
Measured, it changed nothing: 4.10× lift over random inspection on the honest split against 3.82×
on a random split. The reason is that siblings in a batch share process settings but their defects
are drawn independently, so there is little to memorise. The split stays, because judging a model
on welds laid before the ones it trained on would be wrong whatever the measurement says — but the
result is reported as it came out. Comparing across the two needed care as well: average precision
starts at the base rate, and the two test sets have different base rates, so both are divided by
their own base rate before being compared.

### The generator, and two bugs worth keeping in the write-up

Defect probability comes from a logistic model of the process, with interactions a linear model
cannot see: the right heat input depends on joint thickness, gas starvation matters far more in
damp air, and a cold pass matters far more on thick steel. Two mistakes shaped it:

- **The heat-input formula was out by a factor of sixty**, which put every weld far outside its
  window, flattened the probabilities to the base rate and left the models at 0.5 ROC AUC. A
  generator with no signal in it is worse than no generator, because every downstream experiment
  still runs and still prints numbers.
- **Rescaling the probabilities to hit the target defect rate destroys the signal.** Multiplying
  every probability by a constant drags them all towards the base rate. The intercept is now
  solved for by bisection, which moves the whole curve without flattening it.

The window itself is defined relative to what the shop normally runs at for that thickness, fitted
as a smooth curve, so "too cold" means cold *for this joint*. That is also why the shop's fixed
heat-input rule is no better than chance at ranking welds, which is the baseline this project
exists to beat.

### Costs, because a score does not persuade anybody

£45 an inspection, £850 for a defect that gets past. An inspection that finds a defect still costs
the inspection — the weld is cut out and redone either way — so the saving comes entirely from the
escapes that do not happen. Every policy is priced on the same welds, including the two that
bracket the argument: inspecting everything, and the cheapest threshold in hindsight. The gap
between the cheapest policy and the risk-controlled one, about £205,000 a year, is what the
promise costs, and naming it is more use than defending the model's accuracy.

## Testing

97 tests, about 90 seconds, no network and no fixtures on disk.

- **Property-based (Hypothesis)** on the bounds: always above the estimate they bound, always a
  probability, for any count and sample size.
- **Behavioural** on the risk control: a stricter promise inspects more, more confidence inspects
  more, the controlled threshold is never looser than the naive one, an impossible promise falls
  back to inspecting everything, and the risk is monotone in the threshold.
- **Every query strategy** against an empty model, an exhausted pool and a batch larger than the
  pool, plus the behaviour each claims: uncertainty picks the middle, "most likely defective" buys
  more defects, diversity spreads further than random.
- **Leakage**: no label column can reach the design matrix, the three splits cover every weld
  exactly once, no batch spans training and calibration, and a category unseen in training does
  not crash the pipeline.
- **End to end**: every CLI command on a small shop, and the report command checked for six charts,
  a metrics file and chart sizes under 400 KB so the repository stays small.

One test earns a mention: `test_the_boosted_model_beats_the_rule_on_the_future` uses a
forty-thousand-weld fixture rather than the nine-thousand one, because on nine thousand welds the
model does *not* beat the shop's rule. That is a real finding about how much data this problem
needs, and it is recorded in the fixture's docstring rather than hidden by loosening the assertion.

## Limitations and next steps

- **Exchangeability is the assumption, and it is the one that will eventually fail.** Three
  attempts to break the guarantee — a supplier change, the same change with the supplier not
  recorded, and a rollout from good cells to the worst — all held, because each moved inputs the
  model reads. A new defect mechanism invisible to the sensors would break it, and no amount of
  recalibrating on old labels would catch that. Monitoring the realised miss rate on a small
  random audit sample is the missing piece.
- **The labels are assumed correct.** Radiographs are read by people and disagree with each other
  by a few per cent. Label noise would lower every score and, more awkwardly, loosen the
  guarantee, since the risk is estimated from the same noisy labels.
- **Active learning is simulated with labels already in hand.** A real run buys inspections over
  weeks, during which the process moves; the batches here are instant and the pool is static.
- **One shop, one year and a half.** Transfer between shops, or a model shared across sites with
  per-site calibration, is the obvious next question and is not answered here.
- **No deployment.** There is no model registry, no scoring service and no A/B comparison against
  the current inspection practice; the project stops at the decision and its price.

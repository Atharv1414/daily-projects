# Architecture

```mermaid
flowchart LR
    G[generator.py<br/>5 policy years, renewals,<br/>true claim process, dirty data] --> C[cleaning.py<br/>rules + cleaning log,<br/>large-loss cap and loading]
    C --> F[features.py<br/>rating factors,<br/>GLM and tree views]
    F --> S[temporal split<br/>2021-23 / 2024 / 2025]
    S --> M[models.py]
    subgraph M[models.py]
        B1[book average]
        B2[current tariff<br/>rescaled]
        GLM[Poisson + gamma GLM]
        GBM[Poisson + gamma GBM<br/>tuned on 2024, monotone NCD]
    end
    M --> E[evaluation.py<br/>deviance, Gini, A/E,<br/>double lift, cluster bootstrap]
    M --> P[pricing.py<br/>technical premium,<br/>mispricing, dislocation]
    E & P --> R[reporting.py<br/>charts, metrics.json, report.md]
    CLI[cli.py] --> G
```

`pipeline.run_study` ties the steps together and returns one `StudyResult`; `reporting` only reads it, so every chart and table is produced from the same numbers.

## Key decisions and trade-offs

### Frequency x severity, not one Tweedie model
Claim counts and claim sizes are driven by different things (young drivers crash more often; expensive cars cost more per claim), and pricing teams review them separately. Two models are also easier to explain to a pricing committee. *Rejected:* a single Tweedie pure-premium model, which is simpler but hides which half of the price moved and has a power parameter to tune.

### Temporal split, tuned on the middle year
The models are fitted on 2021-2023, any tuning (the GBM's number of trees) uses 2024, and 2025 is touched once for the final numbers. That is how a tariff is used: priced on the past, judged on next year's claims. A random 80/20 split would put 79.4% of test policies' policyholders in training (their own renewals), rewarding memorisation and hiding drift. *Trade-off:* three training years instead of four, and no protection against a structural break in 2025 itself; the validation-to-test gap is reported so drift is visible.

### Cluster bootstrap by policyholder
Intervals come from resampling whole policyholders, because a customer's renewals share risk. Resampling policies would treat them as independent and make intervals too narrow. 200 resamples keep the full run under a minute; percentile intervals are adequate at this sample size.

### Baselines that a business recognises
The book average shows what any ranking is worth; the current tariff (rescaled to the training years' total claims, so only ranking is compared) is the real bar a new model must clear. A model that only beats the book average is not ready for production.

### Balance property for boosting
A Poisson or gamma GLM with a log link and an intercept reproduces the training total exactly; boosting does not. Both GBM parts are multiplied by a single factor so the training totals match. Without it the GBM under-priced the 2025 book by 6% (A/E 1.06), which looks like a ranking problem in some metrics but is really a level problem.

### Monotone no-claims discount
The GBM is constrained so more no-claims years never raises the frequency. Customers, brokers and the FCA expect NCD to behave like this, and an unconstrained model can learn noise wiggles that would be indefensible in a complaint.

### Large losses capped at £100,000
Severity models are fitted on capped claims; the capped excess is spread as a flat loading per exposure-year (£13.65). A handful of six-figure injury claims would otherwise dominate the gamma fit. *Trade-off:* the loading is flat, so segments more prone to large losses (young drivers, injury claims) are slightly under-priced for them.

### Synthetic data with a known truth
Generating the book lets the study measure something real data cannot: how close each model gets to the true claim frequency (correlation of predicted and true log frequency). The true process is mostly log-linear with one interaction, which is why the GLM gets closer than the GBM: an honest reason the GBM does not win here, and a reminder that the result depends on the shape of the real risk.

## Testing

40 tests: generator determinism and realism, every cleaning rule, reconciliation of claim costs through cleaning, settings validation, metric properties (Gini invariance to monotone transforms and Lorenz bounds via Hypothesis, deviance minimised at the true rate, double-lift normalisation, whole-policyholder bootstrap), model contracts (fit before predict, balance, monotone NCD, tuning on validation only, recovered effect directions), pricing formula round trip, dislocation and mispricing totals, and end-to-end CLI runs.

## Limitations and next steps

- **No claims development:** all 2025 claims are treated as fully reported and settled. Real data needs IBNR and development factors, and the most recent year would be held back or developed.
- **No inflation or trend:** costs do not inflate year to year; a real study would trend claims to the rating period.
- **Pricing practice:** UK rules (FCA GIPP) require renewal prices to be no higher than new business prices; the dislocation analysis shows the scale of change but does not build the capping and transition rules a real rate change needs.
- **Fairness checks:** the models use no protected characteristics, but proxy effects (for example region and age) should be reviewed under the FCA's Consumer Duty before deployment.
- **Interactions in the GLM:** adding the young driver x vehicle group term the GBM found would be the natural next GLM iteration.

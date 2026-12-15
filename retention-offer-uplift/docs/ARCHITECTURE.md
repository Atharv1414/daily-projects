# Architecture

## Flow

```mermaid
flowchart TD
    G[generator: pilot + hidden truth] --> C[cleaning: fixes, log,<br/>drop columns recorded after the offer]
    C --> E{Experiment check<br/>split ratio, balance}
    E -->|broken| STOP[Refuse to continue]
    E -->|random| S[Split: train 50%, validation 20%, test 30%]
    S --> T[Train: five uplift learners + churn risk]
    T --> V[Validation: choose the learner,<br/>give churn risk its best cut-off]
    V --> R[Refit on train + validation]
    R --> X[Test set, opened once:<br/>Qini, profit, calibration]
    X --> O[Report, charts, call list]
    G -. true effects .-> A[Audit only:<br/>true profit, robustness, pilot size]
```

| Module | Job |
|---|---|
| `config.py` | Settings and economics, checked on creation |
| `generator.py` | The pilot, the old agent log, and the true effect on every customer |
| `cleaning.py` | Cleaning with a log, the experiment check, features, splits |
| `learners.py` | Churn risk, logistic with interactions, S, T, R and doubly robust learners |
| `policy.py` | Costs and values, expected gain, policy profit estimate |
| `evaluation.py` | Qini curve, paired bootstrap, bands, calibration |
| `observational.py` | What the non-random data would have said |
| `pipeline.py` | The study, in order |
| `robustness.py` | The same study on fresh pilots |
| `reporting.py`, `cli.py` | Output |

## Decisions

### The target is profit, not retention

An offer to somebody who would have stayed is £36 given away, and most customers would have stayed. So the decision rule is `stay_with × (value − discount) − stay_without × value − call cost > 0`. It needs both the effect of the offer and the chance of staying without it. A model that only ranks by effect cannot say where to stop.

### Written-out learners instead of a causal library

`causalml` and `econml` have all of these. Each learner here is 10 to 20 lines on top of scikit-learn, which makes the difference between them visible and testable, and avoids two heavy dependencies. The tests give every learner a world where the answer is known, and one where there is no effect to find.

### Measuring without seeing the truth

Nobody is ever both offered and not offered, so there is no accuracy score.

- **Qini** ranks customers and compares the offered with the not offered near the top. Ties are broken at random: a constant score must not inherit the order of the file. A test covers it.
- **Profit of a policy** uses only pilot outcomes. The plain version multiplies every outcome by two, so each customer's whole value (about £400) becomes noise. Subtracting a prediction from a model trained on other customers leaves the answer unbiased and cuts the interval by more than half. A test feeds it nonsense predictions and checks that the answer is still right.
- **Comparisons are paired.** Both policies are scored on the same customers, so shared luck cancels.

*Rejected:* scoring models on the profit they predict for themselves. An overconfident model would win.

### A fair opponent

Beating "offer to everyone" or "offer at random" is easy. The real competitor is what companies do now: rank by churn risk. It gets the same data, the same algorithm and the most profitable cut-off on the validation set.

### The test set is opened once

The learner is chosen by validation Qini. On the test set another learner scored higher (T, 9.2 against 8.3). The choice was not changed, because picking the test winner would make the test result an overestimate. The bootstrap shows that the gap is noise anyway.

### Synthetic truth is for auditing only

True effects never enter a feature, a choice or an interval. They answer three questions that real data cannot: did the estimate land near the truth, was the result luck (`robustness`), and how big did the pilot have to be.

The generator was adjusted once, early on, after a first look at model output: churn near the end of a contract was raised from 11% to 14% and more customers were made price-sensitive, because the first version left almost nothing for any policy to gain. It was not changed after that. Results describe this invented market, not broadband in general.

## Findings worth arguing about

- **The pilot alone does not settle uplift against churn risk.** The estimated lead has an interval that includes zero. The audit and the repeats say the lead is real, but a company would only have the interval.
- **The ranking scores cannot tell the models apart.** All the Qini intervals overlap. Uplift wins on profit because it is better in the first tenth of customers, which is the only part that pays.
- **Adjustment repaired the old log completely.** That is the generator being kind: everything the agents reacted to is in the data. In real life it would include the tone of a phone call.

## Known limitations

- One offer, one size. A real pilot would test several, which needs a different policy step.
- Effects are measured after 90 days, but value is counted for 24 months. If the discount only delays leaving, profit is overstated.
- Everyone who stays after an offer is assumed to take the discount.
- Customers in the same household or street are treated as independent.

## Next steps

Keep leaving a random 5% of good prospects alone in production, so the effect can still be measured. Retrain when the calibration slope drifts. Test a smaller discount on the customers just above break-even.

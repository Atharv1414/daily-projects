# 📞 Broadband Retention Offers: Who Is Worth a Discount?

A broadband company wants to stop customers leaving at the end of their contract, so it phones them with a discount. Most of them would have stayed anyway, and some only start looking around because of the call. This project uses a randomised pilot of 80,000 customers to predict the **effect** of the offer on each person (uplift modelling) and judges the result in pounds against the usual practice of calling whoever looks most likely to leave. Fibrelark Broadband and its customers are invented, which has one advantage: the true effect on each customer is known, so the conclusions can be checked.

## 🏛 Architecture

```mermaid
flowchart LR
    P[Randomised pilot] --> C[Clean and check<br/>the split]
    C --> T[Train five<br/>uplift learners]
    T --> V[Validation:<br/>choose one]
    V --> X[Test once:<br/>profit and ranking]
    X --> O[Call list,<br/>report, charts]
    K[Known true effects] -. audit only .-> X
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, scikit-learn, pandas, NumPy, SciPy, matplotlib, pytest + Hypothesis. S, T, R and doubly robust learners written from scratch

## 🧩 The problem

A discount of £3 a month for a year costs £36, plus £2.50 for the call. A customer who stays is worth about £400 over two years. That looks like an easy decision until you count everyone who takes the discount and was never going to leave.

Ranking by churn risk seems sensible and misses the point. Somebody moving house is very likely to leave, and no discount will stop them. The customer to call is the one whose mind the offer changes.

## 📊 Key insights

All figures are from `retention-uplift run` and are per 1,000 customers, compared with offering nobody a discount.

| Policy | Share offered | Estimated profit (95% interval) | True profit |
|---|---:|---:|---:|
| Offer to everyone | 100% | -£26,522 (-£29,951 to -£23,093) | -£26,159 |
| Highest churn risk, best cut-off | 18.0% | £974 (-£1,110 to £3,057) | £1,360 |
| **Predicted uplift** | **8.5%** | **£2,346 (£888 to £3,805)** | **£2,934** |
| Perfect knowledge | 10.6% | | £3,401 |

![Profit by share offered](reports/profit_by_share.png)

1. **Offering the discount to everyone loses about £26 a customer,** even though it works: it raises the share who stay by 2.1 points (1.6 to 2.6).
2. **Uplift targeting makes money with half the calls.** It is the only policy whose interval is clearly above zero.
3. **One pilot does not prove it beats churn risk.** The estimated lead is £1,373 with an interval from -£367 to £3,112. Because the data is synthetic I could repeat the whole study on 12 fresh pilots: uplift won all 12, by £2,802 to £1,341 on average. A real company would have only the first interval.
4. **The choice of algorithm hardly mattered.** Five different learners were chosen at least once across the 12 repeats, and on the ranking score none is clearly better than another, or than churn risk. The gain comes from asking the right question.
5. **The rule is simple enough to say aloud.** Offer it when the price has just gone up by more than about 6% and a rival has fibre in the street. A three-question version makes the same decision as the model for 94.7% of customers.

### Likely to leave is not the same as likely to be kept

![Risk against uplift](reports/risk_against_uplift.png)

The grey band along the bottom right is the trap: high risk, no effect.

### The old data pointed the wrong way

![Observational bias](reports/observational_bias.png)

Before the pilot, agents chose who got an offer, and they chose people who were already unhappy. In that log, customers with an offer were 5.4 points **more** likely to leave. Adjusting for what is recorded about them recovers the truth here, but only because this invented log contains everything the agents reacted to. A real one would not.

### The pilot had to be big

![Pilot size](reports/pilot_size.png)

With 5,000 customers to learn from, the same method loses money on average.

More charts and all tables: [reports/report.md](reports/report.md).

## ✨ Features

- **Experiment checks first:** the run stops if the split is not random or the groups are not alike.
- **No peeking:** a column recorded after the offer (`call_outcome`) is dropped, the learner is chosen on validation data, and the test set is used once.
- **Five uplift learners** behind one small interface, each tested on a world with a known answer and on one with no effect at all.
- **A strong baseline:** churn risk gets the same data, the same algorithm and its best cut-off.
- **Profit estimates from the pilot's own outcomes,** with the noise cut by more than half and a test that bad predictions cannot bias them.
- **A call list** with the expected gain, risk and effect for each customer.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
retention-uplift check                       # clean the data, check the split
retention-uplift run                         # full study, about 90 seconds, writes reports/
retention-uplift call-list --limit 500 --out calls.csv
retention-uplift robustness --repeats 12     # the study again on fresh pilots, a few minutes
```

## 📟 Example output

```text
customer_id  expected_gain_gbp  chance_of_leaving  offer_effect_points  price_rise_pct  rival_fibre  faults_90d  days_to_contract_end
  FB0044889             135.25              0.272                 17.6            10.7            1           0                    41
  FB0028523             132.54              0.456                 16.8            10.4            1           1                    39
  FB0047686             129.73              0.316                 18.7            14.9            1           0                    22
```

```text
uplift made more than churn risk in 12 of 12 pilots; average per 1,000: 2,802 against 1,341, best possible 3,361
```

## 🏗 Project structure

```
retention-offer-uplift/
├── src/retention_uplift/
│   ├── config.py          settings and economics
│   ├── generator.py       the pilot, the old agent log, the hidden truth
│   ├── cleaning.py        cleaning log, experiment check, features, splits
│   ├── learners.py        churn risk and five uplift learners
│   ├── policy.py          profit, expected gain, policy value
│   ├── evaluation.py      Qini, paired bootstrap, bands, calibration
│   ├── observational.py   what the non-random data would have said
│   ├── pipeline.py        the study, in order
│   ├── robustness.py      the study on fresh pilots
│   └── reporting.py, cli.py
├── tests/                 59 tests
├── reports/               report, metrics, charts, robustness.csv
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Causal machine learning:** estimating an effect nobody can observe directly, and knowing why a randomised pilot beats a clever model on biased data.
- **Evaluation discipline:** leakage removed, choice and test kept apart, paired comparisons, intervals on everything, and inconclusive results reported as inconclusive.
- **Business framing:** the model is judged on profit after the cost of discounts nobody needed.
- **Implementation from the method up:** cross-fitting and doubly robust scores, with tests for the property that gives them their name.
- **Communication:** a three-question rule that a call centre could use tomorrow.

## 🧪 Running tests

```bash
ruff check . && ruff format --check . && pytest -q
```

59 tests cover the data faults, the experiment check, every learner, the profit arithmetic by hand, the estimators against known answers, and a small end-to-end study.

## 📄 License

MIT. Fibrelark Broadband is invented and all data is synthetic.

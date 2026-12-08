# 🚗 Motor Insurance Pricing: GLM vs Gradient Boosting

A pricing study for a UK private motor insurer: five years of policies and claims (201,000 policy-years, 11,900 claims), a frequency-severity GLM and a gradient-boosted alternative, both judged against the insurer's **current tariff** on a year neither model has seen. The evaluation is the kind a pricing committee would accept: a temporal split, Poisson deviance, Gini, calibration, double-lift charts and cluster-bootstrap intervals. The headline is honest: **both new models clearly beat the current tariff, and the GBM does not beat the GLM**.

![Double lift: GLM vs current tariff](reports/double_lift_glm_tariff.png)

## 🏛 Architecture

```mermaid
flowchart LR
    G[Synthetic book<br/>renewals, true claim process,<br/>dirty data] --> C[Cleaning<br/>9 logged rules,<br/>large-loss cap]
    C --> F[Rating factors<br/>GLM + tree views]
    F --> S[Temporal split<br/>2021-23 train / 2024 tune / 2025 test]
    S --> B[Baselines<br/>book average, current tariff]
    S --> M[Poisson + gamma GLM<br/>Poisson + gamma GBM]
    B & M --> E[Deviance, Gini, A/E,<br/>double lift, bootstrap CIs]
    B & M --> P[Technical premium,<br/>mispricing, dislocation]
    E & P --> R[Charts, metrics.json, report.md]
```

Design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Machine Learning Engineer · **Stack:** Python, pandas, NumPy, scikit-learn (PoissonRegressor, GammaRegressor, HistGradientBoosting with Poisson/gamma losses and monotone constraints), SciPy, matplotlib, pytest + Hypothesis, ruff.

## 🧩 The problem

Every motor insurer prices with a model of how often a customer will claim and how much each claim will cost. Get the ranking wrong and the book quietly cross-subsidises: careful drivers overpay, risky ones underpay, and price comparison sites hand you exactly the customers you have underpriced. The question here is the one a pricing team faces when a data scientist proposes gradient boosting: **does it rank risk better than a well-built GLM, and do either of them beat what we charge today, by enough to be sure?**

## ✨ Features

- **Realistic book:** driver age, licence years, no-claims discount (NCD), ABI vehicle group, vehicle age and value, mileage, 12 UK regions, cover, voluntary excess, monthly payment and telematics; 80% of customers renew, ageing a year and earning or losing NCD; claims split into accidental damage, third-party property, injury (with a Pareto tail of serious cases), theft and windscreen.
- **A known truth:** the claim process is defined in code (a U-shaped age curve, a young-driver x powerful-car interaction, telematics and mileage effects), so the study can measure how close each model gets to it, which real data never allows.
- **Cleaning with a log:** duplicated migration rows, impossible exposures, vehicle values keyed in pence, missing mileage (imputed by region and age band, with a flag), duplicated, orphaned, out-of-period and nil claims, and large losses capped at £100,000 with the excess spread back as a loading.
- **Baselines first:** the book-average rate, and the insurer's current tariff converted back to pure premiums and rescaled to the training years.
- **GLM:** Poisson frequency and gamma severity with log links, banded age and vehicle group, readable relativities against a typical customer.
- **GBM:** histogram gradient boosting with Poisson and gamma losses, NCD constrained to be monotone, number of trees chosen on 2024 only, and a balance correction so totals match.
- **Evaluation:** Poisson deviance, ordered-Lorenz Gini, actual/expected overall and by decile, double-lift charts, and 95% intervals from a bootstrap that resamples whole policyholders.
- **Business translation:** technical premium (expenses, commission, profit, 12% IPT), where today's tariff misprices, and a dislocation analysis of how many customers' prices would move by how much.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
motor-pricing run                     # full study: ~35 s on a laptop, writes reports/
motor-pricing run --policies 10000 --bootstrap 50   # quicker
motor-pricing data --out data/        # export the generated policies and claims as CSV
pytest -q
```

## 📊 Key insights

Real output of `motor-pricing run` (2025 test year, 39,962 policies, 2,183 claims):

```text
model            deviance   gini    A/E    mean pure premium
book average     0.3367   0.009  0.943  £290.77
current tariff   0.3303   0.161  1.014  £270.40
GLM              0.3259   0.208  1.026  £267.07
GBM              0.3262   0.214  1.023  £267.83

gini GBM                         0.2141 [0.1624, 0.2623]
gini GLM                         0.2082 [0.1569, 0.2672]
gini current tariff              0.1614 [0.1139, 0.2191]
gini gain GBM - GLM              0.0059 [-0.0112, 0.0215]
gini gain GLM - current tariff   0.0468 [0.0248, 0.0702]
deviance reduction GBM vs GLM    -0.0004 [-0.0011, 0.0004]

correlation with true log frequency: current tariff 0.753, GLM 0.952, GBM 0.924
random 80/20 split: 79.4% of test policies have a policyholder in training
```

1. **The GLM is a clear improvement on today's tariff.** Gini rises from 0.161 to 0.208, and the 95% interval for the gain (+0.025 to +0.070) excludes zero. In the double-lift chart above, where the GLM and the current tariff disagree most, actual claims follow the GLM almost exactly.
2. **The GBM does not beat the GLM.** Its Gini is 0.006 higher on 2025 but the interval runs from -0.011 to +0.022, its deviance is slightly worse, and on the 2024 validation year its Gini was lower (0.174 vs 0.197). Against the known truth the GLM is closer (correlation 0.952 vs 0.924). The true risk here is mostly multiplicative, which is exactly what a GLM assumes; boosting's extra flexibility mostly fits noise. **Recommendation: deploy the GLM, and add the one interaction the GBM found.**
3. **The GBM did find the interaction the GLM misses:** the 92 drivers under 25 in vehicle groups 30+ cost £795 a year; the GLM prices them at £717, the GBM at £1,061. The segment is tiny, so it barely moves the Gini, but it is a concrete term to add to the GLM.
4. **Today's tariff cross-subsidises heavily.** Actual/expected under current prices: drivers aged 17-20 0.44 (overcharged), 70+ 1.38 (undercharged); telematics customers 0.68 (their discount is missing); London 1.22 and the North West 1.16 underpriced, the South West 0.81 and Scotland 0.82 overpriced; vehicle groups 41-50 1.44.
5. **Moving to the GLM tariff is a big change for customers.** Revenue-neutral, 26.6% of policies would move by more than 25% (13.6% down, 13.0% up), so a real rollout needs capping and phasing.
6. **A random split would have leaked:** 79.4% of test policies under a random 80/20 split belong to a policyholder in the training set. The temporal split avoids that and matches how the tariff will be used.

| Lorenz curves | Calibration by decile |
|---|---|
| ![Lorenz](reports/lorenz.png) | ![Calibration](reports/calibration.png) |

| Mispricing by age under today's tariff | Price change moving to the GLM |
|---|---|
| ![Mispricing](reports/mispricing_by_age.png) | ![Dislocation](reports/dislocation.png) |

![Double lift: GBM vs GLM](reports/double_lift_gbm_glm.png)

The full results (cleaning log, validation metrics, segment tables and the GLM relativity table) are in [reports/report.md](reports/report.md) and [reports/metrics.json](reports/metrics.json). The GLM recovers the planted effects: London 1.40 (true 1.35), South West 0.89 (true 0.85), 17-20-year-olds 2.4 times a typical 40-49-year-old.

## 🏗 Project structure

```
motor-insurance-pricing/
├── src/motor_insurance_pricing/
│   ├── config.py       # settings, loadings, exceptions
│   ├── generator.py    # synthetic book with renewals, true claim process, dirty data
│   ├── cleaning.py     # validation rules with a cleaning log, large-loss cap
│   ├── features.py     # rating factors, GLM and tree feature views, temporal split
│   ├── models.py       # book average, current tariff, GLM, GBM
│   ├── evaluation.py   # deviance, Gini, A/E, calibration, double lift, cluster bootstrap
│   ├── pricing.py      # technical premium, mispricing, dislocation
│   ├── pipeline.py     # the end-to-end study
│   ├── reporting.py    # charts, metrics.json, report.md
│   └── cli.py          # motor-pricing run | data
├── tests/              # 40 tests (unit, property-based, end to end)
├── reports/            # committed charts, metrics.json and report.md from the full run
├── docs/ARCHITECTURE.md
├── Makefile, pyproject.toml
```

## 🎯 Skills demonstrated

- **Honest model evaluation:** leakage-safe temporal split, tuning on a separate year, baselines a business recognises, cluster-bootstrap intervals, and reporting a "no win" for the fancier model with the evidence.
- **Insurance pricing knowledge:** exposure-weighted Poisson and gamma models, Gini and double lift, large-loss treatment, balance property, monotone NCD, technical premium build-up with UK IPT, cross-subsidy and dislocation analysis.
- **ML engineering:** a typed package with clear layers, a common model interface, reproducible seeded runs, a CLI, a logged cleaning pipeline and metrics written to disk for comparison between runs.
- **Testing:** 40 pytest tests including Hypothesis property tests on the metrics, model contracts and end-to-end runs; ruff-clean.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q        # 40 tests, about 15 seconds
```

## 📄 License

MIT. The insurer, customers and claims are synthetic.

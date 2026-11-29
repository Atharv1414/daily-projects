# 📉 SaaS Subscription Retention Analysis

[![CI](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![SciPy](https://img.shields.io/badge/SciPy-8CAAE6?logo=scipy&logoColor=white)
![matplotlib](https://img.shields.io/badge/matplotlib-11557c)

## 🧩 Business problem

A B2B SaaS company (project-management software sold per seat on Starter, Growth and Enterprise plans) has grown to **£1.22m MRR (£14.6m ARR)**, but the board has noticed that growth is costing more every quarter: gross churn is rising and nobody can say which customers are leaving, when, or why. The Head of Revenue Operations wants the standard SaaS retention metrics built properly (MRR movements, NRR/GRR, cohort retention), a view of *when* in the lifecycle customers leave, and evidence for which levers (onboarding, annual billing, channel mix, pricing) are worth acting on, including whether April 2025's Starter price rise cost more customers than it earned. The data are a seeded synthetic subscription book, so every number below is reproducible.

![Monthly MRR movements](docs/figures/1_mrr_movements.png)

**Role focus:** Data Analyst · **Stack:** Python, pandas, NumPy, SciPy, matplotlib, pytest

## 🎯 Skills demonstrated

- **SaaS KPI definition:** MRR bridge (new / expansion / contraction / churn / reactivation) that reconciles to the penny, trailing-12-month NRR and GRR, logo churn
- **Cohort analysis:** signup-cohort retention matrices (logo and revenue) that keep unobserved cells empty, so young cohorts never look churned
- **Survival analysis:** Kaplan-Meier with right censoring, Greenwood confidence bands and a k-sample log-rank test, written from first principles and checked against hand calculations
- **Statistical testing:** discrete-time churn hazards with Wilson intervals, chi-square tests of independence, a two-proportion z-test for the price-rise impact
- **Data quality:** explicit data contracts (duplicates, negative MRR, orphan records, impossible dates) checked before any metric is computed
- **Communicating insight:** charts and a findings summary that turn the numbers into recommendations a revenue team can act on

## ✨ Features

- Seeded generator for 2,500 accounts and ~20k account-months with realistic plan, billing, channel, onboarding and seat-change behaviour
- Validation layer that lists every broken rule at once
- MRR movement waterfall, NRR/GRR, logo churn rate by month
- Logo and revenue cohort retention matrices plus a weighted average retention curve
- Kaplan-Meier survival curves by plan with 95% bands; log-rank test across plans
- Churn-driver table for any segment column (rate, CI, chi-square p-value)
- Before/after test of the April 2025 Starter price rise
- Four publication-quality charts and a machine-readable `summary.json`, all from one command
- 26 pytest tests, 98% coverage

## 🏛 Architecture

```mermaid
flowchart LR
  G[data_generator<br/>seeded accounts + monthly snapshots] --> V[validation<br/>data contracts]
  V --> M[metrics<br/>MRR bridge, NRR/GRR]
  V --> C[cohorts<br/>retention matrices]
  V --> S[survival<br/>Kaplan-Meier, log-rank]
  V --> D[drivers<br/>account-month hazards, tests]
  M & C & S & D --> R[report]
  R --> F[docs/figures/*.png]
  R --> J[docs/summary.json]
  R --> O[console summary]
```

Design decisions and the data dictionary: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/saas-subscription-retention
pip install -e .
saas-retention report          # or: python -m saas_retention report
```

## 🖥 Example output

Real output of `saas-retention report` (default seed 42):

```text
SaaS Subscription Retention - summary
========================================
Accounts analysed        : 2,500 (19,902 account-months)
Closing MRR / ARR        : £1,219,050 / £14,628,600
Active accounts          : 1,608
NRR / GRR (trailing 12m) : 90.6% / 77.9%
Avg monthly logo churn   : 4.9%
Logo retention M3 / M12  : 81.3% / 52.6%
12-month survival by plan: Enterprise 84.6%, Growth 66.1%, Starter 42.6%
Log-rank (plan)          : chi2=204.26, p=4.4e-45

Last 12 months MRR movements (£):
  new               787,940
  expansion         140,462
  reactivation            0
  contraction        50,326
  churn             173,430

Monthly churn by driver:
  plan                  Starter 7.2%, Growth 3.3%, Enterprise 1.1%  (chi2 p=1.6e-49)
  billing               Monthly 7.3%, Annual 1.2%  (chi2 p=9.6e-79)
  onboarding_completed  False 7.0%, True 3.8%  (chi2 p=6.6e-22)
  channel               Paid Search 6.3%, Outbound 4.6%, Organic 4.5%, Partner 3.5%  (chi2 p=2.0e-08)
  region                North America 5.0%, EU 4.9%, UK 4.8%  (chi2 p=8.3e-01)

Starter price rise (Apr 2025): churn 7.0% -> 10.6% (z=3.49, p=4.8e-04)

Charts and summary.json written to docs/
```

| Cohort retention | Survival by plan | Churn drivers |
|---|---|---|
| ![Cohort retention](docs/figures/2_cohort_retention.png) | ![Survival](docs/figures/3_survival_by_plan.png) | ![Drivers](docs/figures/4_churn_drivers.png) |

## 💡 Key insights

1. **Growth is masking a leaky bucket.** NRR is **90.6%** and GRR **77.9%**: the base that was paying a year ago now pays 9% less, and without expansion it would pay 22% less. In the last 12 months churn and contraction removed **£224k of MRR**, 28% of everything new sales added (£788k).
2. **Billing term is the strongest lever.** Monthly-billed accounts churn **7.3% a month** against **1.2%** for annual (p ≈ 1e-78). Annual customers do not vanish, though: average logo retention drops **11 points at month 12** (63.6% → 52.6%) as first renewals come due, so renewal management needs to start before month 11.
3. **Onboarding nearly halves churn.** Accounts that completed onboarding churn **3.8% a month** vs **7.0%** for those that did not (p ≈ 7e-22). With 39% of accounts never finishing onboarding, it is the cheapest retention win available.
4. **Plan and channel matter; region does not.** 12-month survival is **42.6%** on Starter, **66.1%** on Growth and **84.6%** on Enterprise (log-rank χ² = 204, p ≈ 4e-45). Paid Search customers churn **6.3%** a month vs **3.5%** from partners, which should feed into channel CAC payback. Region shows no difference (p = 0.83).
5. **The Starter price rise cost customers.** Starter churn went from **7.0% to 10.6% a month** in the quarter after the April 2025 rise (z = 3.49, p = 0.0005). The 17% price uplift should be weighed against that extra churn before the next pricing change; a grandfathering or annual-discount offer is worth testing.

**Recommendations:** make onboarding completion a tracked KPI with a CSM nudge for accounts not onboarded by day 30; offer an annual-billing discount to monthly Starter and Growth accounts at month 2-3; start renewal outreach at month 10; rebalance acquisition spend from Paid Search towards partners.

## 🧰 Usage

| Command | What it does |
|---|---|
| `saas-retention report` | Run the full analysis, print the summary, write charts and `summary.json` to `docs/` |
| `saas-retention report --accounts 5000 --seed 7 --out out/` | Same, with a different book size, seed or output folder |
| `saas-retention generate --out data/raw` | Export the synthetic `accounts.csv` and `subscription_snapshots.csv` |
| `python -m saas_retention ...` | Module form of the same commands |

## 📁 Project structure

```text
saas-subscription-retention/
├── src/saas_retention/
│   ├── __init__.py
│   ├── __main__.py         # python -m saas_retention
│   ├── cli.py              # argparse CLI (report, generate)
│   ├── data_generator.py   # seeded synthetic subscription book
│   ├── validation.py       # data contracts
│   ├── metrics.py          # MRR bridge, NRR / GRR, logo churn
│   ├── cohorts.py          # cohort retention matrices
│   ├── survival.py         # Kaplan-Meier, log-rank
│   ├── drivers.py          # churn hazards by segment, significance tests
│   ├── charts.py           # matplotlib figures (Agg backend)
│   └── report.py           # orchestration and summary
├── tests/                  # 26 pytest tests
├── docs/
│   ├── ARCHITECTURE.md     # design decisions and data dictionary
│   ├── figures/            # generated charts
│   ├── sample_output.txt
│   └── summary.json
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🛠 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                      # 26 tests with coverage report
```

## 📄 License

MIT. See [LICENSE](LICENSE).

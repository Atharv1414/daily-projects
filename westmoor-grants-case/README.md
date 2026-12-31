# 🎗 Westmoor Trust: Grant Pipeline and Restricted Fund Allocation

A full business case for a fictional UK youth mental-health charity that raises about
£2.1m a year, almost all of it restricted. Two problems, one case:

1. **Which bids are worth writing.** 870 bids over four years, 1,143 officer days,
   890 of them spent on bids that lost. A logistic model fitted on three years and
   tested on the fourth ranks well enough that the same budget of officer time, spent
   on the best-scoring bids, wins **£15,916 per officer day against £12,224**.
2. **Which grant should pay for which cost.** Restricted grants only pay for certain
   categories, inside a window, under an overheads cap, often with a monthly ceiling.
   Matching them by hand — the charity's "earliest expiry first" rule — recovers
   £5.52m of £9.41m of spending. An optimal allocation recovers **£6.05m: £534,062
   more**, money the charity has already been awarded and is handing back.

The allocation is solved as a min-cost maximum-flow problem written from scratch, and
checked against an independent linear programme in the tests.

![How much of the charity's spending the grants actually cover](reports/recovery-by-strategy.png)

![Money handed back to funders, by the year the grant closed](reports/unspent-by-year.png)

## 🏛 Architecture

```mermaid
flowchart LR
    D[data.py<br/>920 bids · 203 grants · 1,968 cost lines, seeded] --> P[pipeline.py<br/>time split, triage rules]
    P --> L[logistic.py<br/>IRLS, odds ratios, AUC, calibration]
    D --> A[allocation.py<br/>min-cost max-flow vs two greedy rules]
    L --> R[report.py]
    A --> R
    R --> F[finance.py<br/>NPV · IRR · payback · tornado · Monte Carlo]
    R --> O[reports/findings.md<br/>+ 8 charts]
```

Design decisions, the trade-offs and the limitations are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The business analysis — current and
future state process maps, stakeholders and RACI, a MoSCoW backlog with Gherkin
acceptance criteria, the options, the risk register and the benefits measures — is in
[docs/BUSINESS-CASE.md](docs/BUSINESS-CASE.md).

**Role focus:** Business Analyst · **Stack:** Python, pandas, NumPy, matplotlib,
Hypothesis, SciPy (tests only)

## 🧩 The problem

Restricted funding does not give a charity money; it gives permission to spend money
on particular costs, within a window, subject to caps. Anything not claimed by the
deadline goes back to the funder. Anything not covered comes out of unrestricted
reserves — the money that pays for the finance officer, the premises and the deficit.

Westmoor's finance officer allocates costs to grants in month order, charging each to
whichever eligible grant expires soonest. It is a sensible rule. The business case
quantifies what it costs, and what to do instead.

## ✨ What is in it

- **A seeded charity**: 920 bids, 203 grants with real restrictions (32% of grants,
  worth £2.57m, will not pay for staff at all), 1,968 monthly cost lines, four years.
- **A logistic regression written out by hand** — IRLS with a ridge guard against
  separation, odds ratios with confidence intervals, p-values, McFadden R², AUC and a
  calibration table, all reported on a held-out year.
- **Three triage rules compared on the same held-out year**: write everything
  (today), break even on expected value, and a fixed budget of officer days spent
  top-down. The budget rule is recommended, and the case states plainly that it
  forgoes £315,874 of awards to save 87.3 officer days.
- **A min-cost max-flow allocation engine**, written from scratch in integer pence,
  with eligibility, windows, award limits, overhead caps and monthly ceilings all
  carried as capacities.
- **A financial appraisal**: four options, five years, 3.5% Green Book discounting,
  NPV, IRR, discounted payback, benefit-cost ratio, a one-at-a-time tornado and a
  10,000-run Monte Carlo over the assumptions nobody can promise.
- **Eight charts** and a generated paper: no figure in the write-up is typed by hand.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
python -m westmoor_grants            # writes reports/findings.md and the charts
```

## 📊 Key insights

Real output from `python -m westmoor_grants`:

```
Bids 870, win rate 23.3%
Model AUC 0.6834
  earliest expiry (today)    claimed £5,519,058  unspent £98,147
  largest remaining          claimed £5,480,429  unspent £351,972
  optimal (flow)             claimed £6,053,120  unspent £1,153
Recovery gap £534,062 over four years
  Do nothing                             NPV £0
  Bid triage only                        NPV £128,505
  Allocation tool only                   NPV £494,514
  Both, plus a part-time funding officer NPV £538,025
Recommended: Both, plus a part-time funding officer
```

**1. The same costs, the same grants, £534k apart.** All three rules see identical
data. The difference is only which grant gets charged for what. Over four years the
optimum covers 64.3% of the charity's spending from grants against 58.7% today, and
leaves £1,153 unspent instead of £98,147.

**2. The levers are the ones the team can pull.** Co-designing a bid with the funder
more than doubles the odds (odds ratio 2.33, 1.54–3.52, p < 0.001); having match
funding in place raises them by 61% (1.06–2.43, p = 0.024). The length of the
relationship, once prior awards are accounted for, does almost nothing (1.01,
0.85–1.20) — which is not what the fundraising team expected.

**3. A modest model is enough.** AUC 0.68 on a year it has never seen is unremarkable
as a model, and sufficient as a decision rule: spending 204 officer days on the
best-scoring bids instead of 291 on everything wins £3.24m of the £3.56m actually
awarded.

**4. The recommendation survives pessimism, and the paper says where it would not.**
99% of 10,000 simulated outcomes are positive, with a 10th percentile NPV of £93,852.
The tornado shows one driver dominating — how much of the modelled recovery a funder
actually accepts — so the first recommended action is a pilot against one closed
grant year, not a build.

![Which assumption would change the recommendation](reports/tornado.png)

## 🏗 Project structure

```
westmoor-grants-case/
├── src/westmoor_grants/
│   ├── models.py       # grants, bids, cost lines, allocation results
│   ├── data.py         # the seeded charity: bids, grants, the monthly ledger
│   ├── logistic.py     # IRLS logistic regression, AUC, calibration
│   ├── pipeline.py     # features, time-based split, three triage rules
│   ├── allocation.py   # min-cost max-flow engine and the greedy rules it beats
│   ├── finance.py      # NPV, IRR, payback, tornado, Monte Carlo
│   ├── charts.py       # the eight charts
│   └── report.py       # runs everything and writes findings.md
├── tests/              # 66 tests: unit, property-based, and an LP cross-check
├── docs/ARCHITECTURE.md
├── docs/BUSINESS-CASE.md
└── reports/            # generated: findings.md and the charts
```

## 🎯 Skills demonstrated

- **Framing a business problem, not just analysing data.** Current and future state
  process maps, stakeholders with a named concern each, a scoped backlog with Gherkin
  acceptance criteria, a risk register with owners, and benefits that are measurable
  from systems the charity already has.
- **An options appraisal a finance committee could challenge.** Green Book
  discounting, two benefit streams valued separately because they are believed
  differently, and a recommendation that costs £19,600 a year more than the
  alternative with a stated reason.
- **Honest quantitative work.** A time-based split, calibration reported beside AUC,
  a Monte Carlo that haircuts the headline rather than flattering it, and a "measure
  it first" line in the benefits table where no baseline exists.
- **Algorithms where they earn their place.** The allocation is a flow problem and is
  solved as one, in exact integer arithmetic, with an independent LP check in the
  tests — and benchmarked against the rule the charity actually uses.
- **Testing that covers the maths and the claims.** 66 tests, including property-based
  tests asserting the optimum is never worse than either greedy rule and that the
  whole run is reproducible from a seed.

## 🧪 Running tests

```bash
pytest -q
```

```
66 passed in 21.40s
```

## 📄 License

MIT — see [LICENSE](LICENSE). The Westmoor Trust, its funders, its grants and its
ledger are invented. Any resemblance to a real charity's finances is coincidence.

# ☎️ Failure Demand at an Energy Supplier: Business Case

Why do customers of Fenwater Energy, an invented UK supplier, have to call twice, and what should it pay to fix? This analysis takes 396,000 messy contact records, works out which ones are the same problem coming back, prices them through a proper staffing model, evaluates a pilot, and appraises four options. It recommends fixing the causes over buying a chatbot, and explains why the option with the best headline number isn't the one to choose. The output is a finished business case with a backlog, RACI, KPIs and risk register, all generated and tested by code.

## 🏛 Architecture

```mermaid
flowchart LR
    G[datagen.py<br/>a year of contacts<br/>with real-world faults] --> C[cleaning.py<br/>logged rules]
    C --> L[linkage.py<br/>which contacts are<br/>the same problem?]
    L --> D[demand.py<br/>value or failure demand<br/>+ pilot evaluation]
    D --> S[staffing.py<br/>Erlang A by half hour]
    D & S --> F[finance.py<br/>4 options, NPV,<br/>10,000 simulations]
    A[artefacts.py<br/>stakeholders, RACI,<br/>backlog, KPIs, risks] --> R
    F --> R[report.py + charts.py<br/>BUSINESS_CASE.md,<br/>BACKLOG.md, 7 charts]
```

Design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The result is [docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md), with its [backlog](docs/BACKLOG.md).

**Role focus:** Business Analyst · **Stack:** Python, pandas, NumPy, SciPy, matplotlib, pytest + Hypothesis · queueing theory (Erlang A), cluster-level pilot analysis, options appraisal, Monte Carlo, RACI, MoSCoW + Gherkin

## 🧩 The problem

The Customer Operations Director has promised the board a chatbot to cut calls. Before anyone buys one:

1. How many of these contacts are customers asking for something, and how many are caused by us (**failure demand**)?
2. Advisers tick "resolved" on 92% of contacts. Is that true?
3. A pilot of case ownership cut repeat contacts by a quarter. Does that save money?
4. Which option should be funded, how sure are we, and when does the saving actually arrive?

## ✨ Features

- **Repeats inferred from behaviour,** not from a tick box. The cut-off (17 days) comes from the data: it's the point where another contact stops being more likely a repeat than a coincidence.
- **Checked against the truth.** The generator knows which contacts really belong together. The analysis never sees that, and the tests score it.
- **A staffing model instead of a division.** Erlang A, with callers who hang up, for every half hour of the year. It is verified against a call-by-call simulation.
- **A pilot analysed honestly:** by team, not by contact, leaving out contacts that haven't had time to come back.
- **Savings that can actually be banked:** a post is only saved when somebody leaves, so benefits can't outrun staff turnover.
- **Options judged in the same simulated worlds,** so "how often does D beat B?" has an answer.
- **BA artefacts as tested data:** the tests check the RACI has one accountable person per row, and that every cause the business case promises to fix has a story to deliver it.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
failure-demand summary     # headline numbers, about 8 seconds
failure-demand build       # regenerates docs/BUSINESS_CASE.md, BACKLOG.md and the charts
```

## 📊 Key insights

Output of `failure-demand summary`:

```text
395,742 contacts, 306,402 problems, repeats linked within 17 days
  linkage against the planted truth: precision 81%, recall 82%
  failure demand: 69% of contacts with a known cause
  settled at the first contact: advisers say 92%, customers show 77%

Pilot of case ownership (6 teams against 18)
  came back: 17.1% against 22.9%, ratio 0.75 (95% CI 0.70 to 0.80)
  handling time: +7.0% (+5.3% to +8.7%)

Advisers needed today: 47.7 full time

option               workload   staff      NPV   shortcut NPV    IRR   payback   pays   best
A. Chatbot              -6.3%    -2.7   -£209k         -£124k   none     never     0%     0%
B. Fix the causes      -18.9%    -8.1    £586k          £814k    56%     24 mo   100%    85%
C. Case ownership       -1.2%    -0.5    £165k          -£50k    97%     15 mo    47%     0%
D. Fix and own         -19.5%    -8.4    £647k          £725k    54%     24 mo    98%    15%

Recommended: B. Fix the causes. It breaks even at 45% of the expected effect.
```

- **69% of contacts shouldn't have been needed.** The biggest cause is a bill that was higher than expected, at 11,000 adviser hours a year. The worst for each customer is a smart meter that stops sending readings, at 1.65 contacts a time.
- **92% "resolved" is really 77%.** That is how many customers didn't have to come back.
- **The chatbot doesn't pay in any simulation.** It takes the short, easy contacts, and the licence costs more than the 2.7 posts it frees.
- **Case ownership works and still doesn't save money.** Repeats fall by 25%, but every contact takes 7% longer, which leaves 1.2% less work.
- **The best single estimate picks the wrong option.** On expected values, doing both (D) beats fixing the causes (B), £647k to £586k. Once the pilot's effect is allowed to fade, D wins in only 15% of simulations. The recommendation is B now and a longer trial of ownership.
- **The likely value is £344k, not £586k.** The business case leads with the simulated middle, because most of what can go wrong makes it smaller.
- **The usual spreadsheet shortcut overstates B by £228k.** It counts minutes saved as money from day one.

![Adviser hours by cause](docs/charts/causes.png)

| | |
|---|---|
| ![Value of each option](docs/charts/options.png) | ![Pilot teams against the rest](docs/charts/pilot.png) |
| ![When a repeat becomes a coincidence](docs/charts/window.png) | ![What the answer depends on](docs/charts/tornado.png) |

## 🏗 Project structure

```text
energy-failure-demand-case/
├── src/energy_failure_demand_case/
│   ├── config.py      # every assumption, named
│   ├── datagen.py     # seeded contacts, repeats and export faults
│   ├── cleaning.py    # rules with a log
│   ├── linkage.py     # the window, the links and their score
│   ├── demand.py      # demand types, causes, pilot evaluation
│   ├── staffing.py    # Erlang A, simulation check, posts needed
│   ├── finance.py     # options, NPV/IRR, Monte Carlo, tornado, break-even
│   ├── artefacts.py   # stakeholders, RACI, KPIs, backlog, risks
│   ├── charts.py, report.py
│   ├── pipeline.py    # runs everything once
│   └── cli.py
├── tests/             # 69 tests
├── data/sample_contacts.csv   # 400 raw rows, to see the mess
└── docs/              # BUSINESS_CASE.md, BACKLOG.md, ARCHITECTURE.md, charts/
```

## 🎯 Skills demonstrated

- **Challenging the brief:** the question was "which chatbot?", and the evidence pointed somewhere else.
- **Turning messy records into a defensible measure,** with its error rate stated.
- **Options appraisal:** do nothing, four options, NPV, IRR, payback, sensitivity, break-even, and the chance that each is best.
- **Benefits that Finance will accept:** tied to vacancies, with a KPI and an owner for each.
- **Sound evaluation:** clustered pilot data, follow-up windows, and results that fade.
- **Delivery artefacts:** stakeholder plan, current and future process maps, RACI, MoSCoW backlog with Gherkin traced to the demand each story removes, and a scored risk register.

## 🧪 Running tests

```bash
pytest -q          # 69 tests
ruff check . && ruff format --check .
```

They cover each cleaning rule, linkage on hand-built cases and against the planted truth, recovery of the pilot's planted effects, the queue formulas against a simulation and the textbook Erlang C, finance on known cash flows, and the consistency of the artefacts and report.

## 📄 License

MIT. Fenwater Energy, its customers and its data are invented. Costs and the effect of each fix are illustrative assumptions, listed in `config.py`.

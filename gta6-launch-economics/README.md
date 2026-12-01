# 🎮 GTA VI Launch Economics: Who Earned What

**An end-to-end business and data analysis of the biggest entertainment launch in history, built from public data.**

Grand Theft Auto VI launched on 19 November 2026 and Rockstar announced **$3.79 billion in day-one retail sales**.
Everyone quoted that number; nobody broke it down. This project answers the questions a commercial, finance or
insights team would get the next morning:

1. **How much did the company actually earn?** And does it reconcile with the company's own outlook?
2. **How much did the streamers earn** from the 420 million hours people spent watching?
3. **What did the launch do to the internet**, and did investors react?

### **[▶ Open the live interactive dashboard](https://atharv1414.github.io/gta6-launch-economics/)**

Change the assumptions and watch the answers move ·
[One-page briefing](docs/BRIEFING.md) · [Excel model](reports/gta6_launch_economics.xlsx) ·
[Interview notes](docs/INTERVIEW.md)

![Where the $3.79bn went](docs/images/1_money_split.png)

## 📌 Key findings

| Question | Answer (base case) | Range |
|---|---|---|
| What Take-Two kept from day one | **$2.39bn** (63% of $3.79bn) | $2.26bn to $2.59bn |
| What Sony and Microsoft took in store fees | **$0.82bn** | |
| Copies the money implies | **42.7m**: about 10m bought on launch day on top of 32.5m pre-orders | 38.8m to 47.1m |
| Day one vs GTA VI's whole quarter in Take-Two's own outlook | **116%-150%**: the public figures and the outlook do not reconcile | |
| What streamers earned in launch week | **$16.8m** (0.7 cents per dollar Take-Two made) | $7.9m to $33.6m |
| What the streams would have cost as adverts | **$33.6m**, twice what creators earned | $8.4m to $75.6m |
| Wikipedia attention on launch day | **750,227 views, 46x normal**; launch week 1.7x Cyberpunk 2077 | |
| Share price | **+8.4% beyond the market on the results / pre-order news** (t = 3.9); launch week +9.7% but not significant (t = 1.7) | |
| Network load | Pre-loads ≈ **6.8 exabytes**, 9% of everything DE-CIX carried in 2025 | |

### The most important finding is a question

![Reconciliation gap](docs/images/7_reconciliation.png)

Take-Two guided **$3.35-3.50bn** of Net Bookings for October-December, ten days before launch. Built up from the
public figures, the quarter comes out at **$4.65-6.23bn**. A gap that size, for a company that already knew its
pre-orders, means something in the public figures does not mean what it appears to. The briefing ranks three
explanations (bundled or discounted copies valued at full retail, a conservative outlook, booking timing) and names
the data that will settle it: Take-Two's results in February 2027. Reporting that gap honestly, instead of
headlining a "51% beat", is the point.

### Where the uncertainty is

![Sensitivity](docs/images/8_sensitivity.png)

Take-Two's share barely moves (each assumption, moved across its whole range, shifts it by about $100m or 4% at most), because the big
deductions (a 30% store fee, VAT rates) are well known. Streamer income is different: it depends mostly on one
number, Twitch income per hour watched, which no platform publishes. The project says so rather than hiding it.

## 🧭 What's in the project

```mermaid
flowchart LR
    subgraph Inputs
      F[Fact register<br/>29 facts, graded A/B/C]
      A[Assumptions<br/>low / base / high + reasons]
      W[Wikimedia API<br/>pageviews]
      P[Market data API<br/>TTWO, QQQ, SONY]
    end
    W & P --> Q{Data-quality<br/>checks}
    Q --> DB[(DuckDB<br/>warehouse)]
    DB --> SQL[SQL analyses]
    F & A --> MON[Revenue split<br/>& streamer model]
    MON --> MC[Monte Carlo<br/>& tornado]
    MON --> FC[Quarter forecast<br/>& reconciliation]
    DB --> ATT[Attention, benchmarks,<br/>event study]
    MC & FC & ATT & SQL --> OUT[Dashboard · Excel model ·<br/>briefing · charts]
```

| Layer | What it does | Where |
|---|---|---|
| **Fact register** | Every published number with source, link, date and a reliability grade: **A** official (SEC filings, company release), **B** measurement firm (Streams Charts, DE-CIX), **C** unconfirmed | [facts.py](src/gta6_launch/facts.py), [SOURCES.md](docs/SOURCES.md) |
| **Assumptions** | Every estimate as low / base / high, each with written reasoning | [assumptions.py](src/gta6_launch/assumptions.py), [ASSUMPTIONS.md](docs/ASSUMPTIONS.md) |
| **Data collection** | Wikipedia pageviews (people, not bots) and daily prices through public APIs, saved to CSV | [fetch.py](src/gta6_launch/fetch.py), [data/](data/) |
| **Data quality** | 16 automated checks (completeness, duplicates, renamed pages, bad price ticks, gaps); a failure stops the build | [quality.py](src/gta6_launch/quality.py), [DATA_QUALITY.md](docs/DATA_QUALITY.md) |
| **SQL** | DuckDB warehouse with the attention, benchmark, language and event-study analyses in SQL (window functions, `FILTER`, `QUALIFY`, `regr_slope`), tested to match the Python | [sql/](sql/), [warehouse.py](src/gta6_launch/warehouse.py) |
| **Models** | Revenue split, implied copies, outlook check, streamer income, Monte Carlo (20,000 draws), tornado sensitivity, quarter forecast | [money.py](src/gta6_launch/money.py), [sensitivity.py](src/gta6_launch/sensitivity.py), [forecast.py](src/gta6_launch/forecast.py) |
| **Statistics** | Spike half-life fitting, launch benchmarking, market-model event study with t-tests and a robustness model | [attention.py](src/gta6_launch/attention.py), [market.py](src/gta6_launch/market.py) |
| **Outputs** | Interactive dashboard, Excel model with live formulas, generated briefing, eight charts | [site/](site/), [reports/](reports/), [docs/](docs/) |

## 📊 The interactive dashboard

**Live: [atharv1414.github.io/gta6-launch-economics](https://atharv1414.github.io/gta6-launch-economics/)**. The source is [site/index.html](site/index.html), a
single self-contained page (Plotly, no server): KPI tiles, scenario
buttons and sliders that recompute the revenue split and streamer income live, the reconciliation chart, attention
and event-study charts with hover detail, tornado charts, and the graded source table. It works in light and dark
mode and on a phone. The calculations in the page are written in JavaScript and **tested against the Python model**
by running them in Node for every scenario.

## 📗 The Excel model

[reports/gta6_launch_economics.xlsx](reports/gta6_launch_economics.xlsx) holds the money calculations as **live
formulas** for finance users:

| Sheet | What it holds |
|---|---|
| Summary | Headline numbers for the scenario in use |
| Inputs | Every assumption (yellow cells) with low, base and high values and a **scenario switch** (C3) |
| Facts | The fact register with grades and links |
| Money | The $3.79bn split, implied copies, income per copy, and the outlook check |
| Streaming | Hours, creator income and platform income by platform; top streamers; advertising value |
| Attention, Market | Results of the Wikipedia and event-study analyses |
| Sources | Every source link |

The tests recalculate the workbook for all three scenarios and compare it cell by cell with Python.

## 🌐 The internet and the market

![Wikipedia attention](docs/images/3_wikipedia_attention.png)

| | |
|---|---|
| ![Launch comparison](docs/images/4_launch_comparison.png) | ![Languages](docs/images/5_languages.png) |

- **Attention:** 750,227 English Wikipedia views on launch day, 46x the October average, and 2.61m in launch week:
  the biggest of seven big launches since 2018, and the fastest fade (12% of peak by day 11). Every one of ten
  language editions jumped at least 24x.
- **Networks:** DE-CIX recorded a Frankfurt record of 22.30 Tbit/s, about 13 full downloads of the 210 GB game every
  second; PlayStation Network had over 9,000 outage reports at midnight.

![Share price](docs/images/6_share_price.png)

- **Investors:** the clear reaction came on 10 November, when results called pre-orders "unprecedented". Launch week
  was within normal swings for the stock: the good news was already priced in.

## 🚀 Run it

```bash
pip install -e ".[dev]"
gta6-launch check     # 16 data-quality checks
gta6-launch summary   # headline numbers
gta6-launch sql       # run the SQL analyses on DuckDB
gta6-launch build     # dashboard, Excel model, charts, briefing, sources, assumptions, data-quality report
gta6-launch fetch     # refresh the Wikipedia and price data (needs internet)
pytest                # 57 tests
```

## ✅ How it is tested

- **Models by hand:** the split, streamer income and forecast are checked against hand calculations.
- **Three implementations, one answer:** Python, SQL (DuckDB) and JavaScript (the dashboard) are tested against each
  other, and the Excel formulas are recalculated and compared with Python.
- **Statistics on known answers:** the event study recovers a planted shock in synthetic data; the half-life fit
  recovers a known decay.
- **Data checks catch real problems:** tests plant a renamed page and a bad price tick and confirm the checks fail.
- **Docs can't drift:** generated documents must match the models, and README figures are checked against them.

## ⚠️ Limits

- **Streamer income is the weakest estimate.** No platform publishes per-hour payouts; the range ($7.9m to $33.6m) is
  wide on purpose, and sponsorship deals are excluded.
- **The reconciliation gap is unresolved** until Take-Two reports in February 2027; the forecast's week-one
  calibration uses an unconfirmed (grade C) estimate.
- **The platform split** of launch-week hours uses Streams Charts' pre-launch shares (Twitch 48%, YouTube and Kick
  26% each).
- **Wikipedia** measures curiosity, not sales, and over-represents English readers. Streams Charts' pages block
  automated access, so its figures come from the outlets that reported them.
- **Share prices:** Take-Two's daily returns were almost unrelated to the index in 2026, so two event-study models
  are shown, and they disagree on the three days around launch.

## 🗂 Deliverables

| Deliverable | Where |
|---|---|
| Interactive dashboard | [live](https://atharv1414.github.io/gta6-launch-economics/) · [source](site/index.html) |
| Briefing with recommendations | [docs/BRIEFING.md](docs/BRIEFING.md) |
| Excel model (formulas, scenario switch) | [reports/gta6_launch_economics.xlsx](reports/gta6_launch_economics.xlsx) |
| SQL analyses | [sql/](sql/) |
| Fact register (graded sources) | [docs/SOURCES.md](docs/SOURCES.md) |
| Assumptions | [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) |
| Data-quality report | [docs/DATA_QUALITY.md](docs/DATA_QUALITY.md) |
| Architecture and decisions | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Interview notes and CV bullets | [docs/INTERVIEW.md](docs/INTERVIEW.md), [docs/CV.md](docs/CV.md) |
| Raw data | [data/](data/) |

Independent analysis, not affiliated with Rockstar Games or Take-Two Interactive.

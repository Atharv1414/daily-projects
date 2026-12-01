# 🎮 GTA VI Launch Economics: Who Earned What

Grand Theft Auto VI launched on 19 November 2026, and Rockstar announced **$3.79 billion in day-one retail sales**,
the biggest launch in entertainment history. This project answers three questions a business or data analyst
would get the next morning:

1. **How much did the company actually earn?** $3.79bn is what players paid, not what Take-Two received.
2. **How much did the streamers earn** from the 420 million hours people spent watching the launch?
3. **What did it do to the internet:** attention, network traffic and the share price?

It combines official filings, published measurements and data I downloaded myself (Wikipedia pageviews and share
prices), keeps every number traceable to a graded source, and puts every estimate in a low / base / high range.

![Where the $3.79bn went](docs/images/1_money_split.png)

## 📌 Findings

| Question | Answer (base case) | Range |
|---|---|---|
| What Take-Two kept from day one | **$2.39bn** (63% of $3.79bn) | $2.26bn to $2.59bn |
| What Sony and Microsoft took in store fees | **$0.82bn** | |
| Copies the money implies | **42.7m**: about 10m bought on launch day on top of 32.5m pre-orders | 38.8m to 47.1m |
| Day one vs GTA VI's whole quarter in Take-Two's own outlook | **116%-150%**: the outlook looks conservative | |
| What streamers earned in launch week | **$16.8m** (0.7 cents per dollar Take-Two made) | $7.9m to $33.6m |
| What the streams would have cost as adverts | **$33.6m**, twice what creators earned | $8.4m to $75.6m |
| Wikipedia attention on launch day | **750,227 views, 46x normal**; launch week 1.7x Cyberpunk 2077 | |
| Share price | **+8.4% beyond the market on the results / pre-order news** (t = 3.9); launch week +9.7% but not significant (t = 1.7) | |
| Network load | Pre-loads ≈ **6.8 exabytes**, 9% of everything DE-CIX carried in 2025 | |

The full write-up, with recommendations, is in [docs/BRIEFING.md](docs/BRIEFING.md).

### 1. The company

Starting from the official $3.79bn, the model removes sales tax and VAT, the 30% digital store fee kept by Sony and
Microsoft, and the retailer and console-maker share of boxed copies. Take-Two keeps about **$56 a copy**.

The most useful check is against Take-Two's own numbers. Ten days before launch it guided **$3.35-3.50bn** of Net
Bookings for October-December. The rest of the company made $1.76bn in that quarter last year and was running 18%
below last year, which leaves **$1.59-2.06bn** for GTA VI. Day one alone already covers 116-150% of that.

### 2. The streamers

![Who earned what](docs/images/2_who_earned.png)

Streams Charts measured 420m hours watched in launch week across Twitch, YouTube and Kick, nearly three times the
previous record. Using platform terms (Twitch creators keep 50% of subscriptions, Kick creators 95%) and published
income-per-hour benchmarks, creators earned about **$16.8m** and the platforms about $11.2m. The most-watched
streamer, TheBurntPeanut (11.43m hours), made roughly **$0.4m in a week**. The money was spread widely: 1,056
channels set personal records.

### 3. The internet

![Wikipedia attention](docs/images/3_wikipedia_attention.png)

| | |
|---|---|
| ![Launch comparison](docs/images/4_launch_comparison.png) | ![Languages](docs/images/5_languages.png) |

- **Attention:** GTA VI's English Wikipedia page drew 750,227 views on launch day, 46x its October average, and
  2.61m in launch week: the biggest launch week of seven big games since 2018, and the fastest fade (12% of peak by
  day 11). Every one of ten language editions jumped at least 24x.
- **Networks:** DE-CIX, the internet exchange operator, recorded a Frankfurt record of 22.30 Tbit/s (19% above its
  previous record), about 13 full downloads of the 210 GB game every second. PlayStation Network had over 9,000
  outage reports at midnight.

![Share price](docs/images/6_share_price.png)

- **Investors:** an event study against the Nasdaq-100 finds the clear reaction came on **10 November**, when
  results described pre-orders as "unprecedented" (+8.4% beyond the market, t = 3.9). Launch week added +9.7%, within
  normal swings (t = 1.7): the good news was mostly priced in already.

## 🧭 How the analysis works

```mermaid
flowchart LR
    F[Fact register<br/>graded A / B / C] --> MONEY[Revenue split<br/>tax, store fees, boxed channel]
    A[Assumptions<br/>low / base / high] --> MONEY
    MONEY --> UNITS[Implied copies<br/>and income per copy]
    MONEY --> G[Check against<br/>Take-Two's outlook]
    F --> S[Streamer income<br/>by platform]
    A --> S
    W[Wikipedia pageviews API] --> ATT[Spike, half-life,<br/>launch comparison, languages]
    P[Share prices] --> ES[Event study<br/>two models]
    MONEY --> MC[Monte Carlo<br/>20,000 draws]
    S --> MC
    G & MC & ATT & ES --> OUT[Briefing, Excel model,<br/>charts]
```

- **Fact register** ([docs/SOURCES.md](docs/SOURCES.md)): every published number with its source and a grade.
  **A** official (Take-Two's SEC filings and press release), **B** measurement firm (Streams Charts, DE-CIX),
  **C** press report or unconfirmed estimate. Calculated numbers never go in the register.
- **Assumptions** ([docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)): each estimate has low, base and high values and a
  written reason. A Monte Carlo draws them all independently.
- **Measured data** (`data/`, refreshed by `gta6-launch fetch`): daily Wikipedia views by people (not bots) from the
  Wikimedia API, and daily share prices for TTWO, QQQ and SONY.
- **Event study:** market model fitted on 120 quiet trading days, with abnormal returns tested by t-statistic. Take-
  Two barely tracked the index this year (beta 0.06), so a beta = 1 model is shown alongside as a check.

## 📗 The Excel model

[reports/gta6_launch_economics.xlsx](reports/gta6_launch_economics.xlsx) holds the money calculations as **live
formulas**:

| Sheet | What it holds |
|---|---|
| Summary | Headline numbers for the scenario in use |
| Inputs | Every assumption (yellow cells) with low, base and high values and a **scenario switch** (C3) |
| Facts | The fact register with grades and links |
| Money | The $3.79bn split, implied copies, income per copy, and the outlook check |
| Streaming | Hours, creator income and platform income by platform; top streamers; advertising value |
| Attention, Market | Results of the Wikipedia and event-study analyses |
| Sources | Every source link |

The tests recalculate the workbook for all three scenarios and check it against the Python model.

## 🚀 Run it

```bash
pip install -e ".[dev]"
gta6-launch summary   # headline numbers
gta6-launch build     # Excel model, charts, briefing, sources and assumptions
gta6-launch fetch     # refresh Wikipedia and share-price data (needs internet)
pytest                # tests, including Excel vs Python for every scenario
```

## ⚠️ Limits

- **Streamer income is the weakest estimate.** No platform publishes per-hour payouts; the range ($7.9m to $33.6m) is
  wide on purpose, and sponsorship deals are excluded.
- **The platform split** of launch-week hours uses Streams Charts' pre-launch shares (Twitch 48%, YouTube and Kick
  26% each); its own launch-week split was described only in words ("Twitch, then YouTube and Kick close").
- **The outlook check** assumes pre-orders are booked at release. Take-Two's February 2027 results will confirm it.
- **Wikipedia** measures curiosity, not sales, and over-represents English readers. Streams Charts' own pages block
  automated access, so its figures come from the outlets that reported them.
- **Share prices:** Take-Two's daily returns were almost unrelated to the index this year, so the market model
  adjusts very little; both models are shown, and they disagree on the three days around launch.

## 🗂 Deliverables

| Deliverable | Where |
|---|---|
| Briefing with recommendations | [docs/BRIEFING.md](docs/BRIEFING.md) |
| Excel model (formulas, scenario switch) | [reports/gta6_launch_economics.xlsx](reports/gta6_launch_economics.xlsx) |
| Fact register (graded sources) | [docs/SOURCES.md](docs/SOURCES.md) |
| Assumptions | [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) |
| Interview notes | [docs/INTERVIEW.md](docs/INTERVIEW.md) |
| Charts | [docs/images/](docs/images/) |
| Raw data | [data/](data/) |

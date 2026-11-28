# 📊 UK & Ireland Commercial Performance Pack

The monthly sales report every commercial team relies on, done properly: a fictional pharma company's UK &
Ireland business, three brands, eleven territories and two currencies. The pack checks the raw export and
logs every fix, compares actual sales with budget and last year, explains the gap with a **volume, mix,
price and FX bridge**, rates each brand and territory red/amber/green, and writes a draft commentary. The
Excel output uses live formulas, so finance can trace any number back to the data.

It comes with the business analysis that justifies building it: requirements, stakeholders, RACI, user
stories with acceptance criteria, and a before-and-after process map.

![Budget to actual bridge](docs/images/bridge.png)

## 🧩 Business problem

The pack was built by hand: two days of copy-and-paste after month-end, three errors in a year, and a single
"vs budget" figure that every brand lead then asked the analyst to explain. See
[docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) and [docs/PROCESS.md](docs/PROCESS.md).

## 📈 What this month's pack says

From [docs/COMMENTARY.md](docs/COMMENTARY.md), written by `commercial-pack commentary` from the data:

- **Net sales £31.1m, 101.7% of budget (+£529k), +18.0% on last year.**
- **Brand N** +£1.56m (112%), almost all **volume**. London and the South West lead.
- **Brand I** −£341k (97%): **Scotland** is −£294k of volume, at 55% of budget in January to June and 82% since,
  consistent with late reimbursement.
- **Brand B** −£692k (90%) with volume close to plan: an adverse **mix** of −£647k as patients move to the
  smaller pack.
- **Ireland**: the July price cut cost −£37k, partly offset by +£7k of **FX**.

| | |
|---|---|
| ![Territories vs budget](docs/images/territories.png) | ![Monthly actual vs budget](docs/images/monthly.png) |

## 🧮 The bridge

Within each brand, at pack level, in constant currency (budget FX rate):

| Effect | Formula | Answers |
|---|---|---|
| Volume | (actual units − budget units) × budget average price | Did we sell more or fewer packs? |
| Mix | Σ budget price × (actual pack units − actual total × budget pack share) | Did the split between packs change? |
| Price | Σ (actual price − budget price) × actual units | Did we sell at a different net price? |
| FX | actual sales at actual rates − actual sales at budget rate | How much is currency, not performance? |

The four effects add up **exactly** to actual minus budget. A Hypothesis property test checks this for any
units, prices and exchange rate, and the workbook rebuilds actual from the effects with a formula and shows
the difference (zero).

## 🗂 Deliverables

| Deliverable | Where |
|---|---|
| Excel pack: Cover KPIs, Brands, Territories, Bridge, Monthly, Data issues, Data (all totals are `SUMIFS` formulas) | [reports/commercial_pack.xlsx](reports/commercial_pack.xlsx) |
| Draft commentary | [docs/COMMENTARY.md](docs/COMMENTARY.md) |
| Charts | [docs/images/](docs/images/) |
| Requirements, stakeholders, RACI, user stories, Gherkin | [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) |
| Current vs future process, gap analysis, benefits | [docs/PROCESS.md](docs/PROCESS.md) |
| Interview notes | [docs/INTERVIEW.md](docs/INTERVIEW.md) |

## 🔎 Data checks

The generator plants the problems a real export has, and the pack must catch them:

| Check | Found | Action |
|---|---:|---|
| Territory code in the wrong case (`nw`) | 1 | Converted to upper case |
| Unknown territory codes | 0 | Would be excluded and sent back to sales ops |
| Exact duplicate rows | 2 | Removed (double export) |
| Negative units | 1 | Kept: a return reduces sales |

## 🚀 Run it

```bash
pip install -e ".[dev]"
commercial-pack build        # workbook, charts and commentary for year to date October
commercial-pack commentary   # print the commentary
pytest                       # 11 tests, including recalculating the workbook's Excel formulas
```

The formula test recalculates the workbook with the [`formulas`](https://pypi.org/project/formulas/) library
and checks the Cover, Brands, Territories and Bridge sheets against the Python analysis.

## ⚠️ Limits

- The company, brands, territories, prices and sales are all invented.
- Net price is taken as given; a real pack would bridge from list price through discounts and rebates.
- One budget version; a real pack also compares with the latest forecast.

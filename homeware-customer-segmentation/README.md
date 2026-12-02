# 🛋 Homeware Customer Segmentation & Basket Analysis

[![CI](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![SciPy](https://img.shields.io/badge/SciPy-8CAAE6?logo=scipy&logoColor=white)
![matplotlib](https://img.shields.io/badge/matplotlib-11557c)

## 🧩 Business problem

A UK online homeware retailer (bedding, bath, kitchen, dining, lighting, decor and candles) sends the same weekly email to all of its ~4,000 registered customers. The CRM manager wants to replace that with targeted campaigns and asks three questions: **who are our most valuable customers and who is slipping away**, **does a segmentation built today actually predict who buys next**, and **which products are bought together**, so the site can recommend them and the buying team can build bundles. This project answers all three from two years of order lines (Dec 2024 to Nov 2026). It uses RFM segmentation, k-means clustering, a forward hold-out test and statistically tested market-basket rules. The data are a seeded synthetic order export, including the duplicates, guest checkouts, returns and postage lines found in real exports, so every number below is reproducible.

![Customers vs revenue by segment](docs/figures/1_segment_shares.png)

**Role focus:** Data Analyst · **Stack:** Python, pandas, NumPy, scikit-learn, SciPy, matplotlib, pytest

## 🎯 Skills demonstrated

- **Customer segmentation:** RFM scoring by quintile, the standard 10-segment R x F map, and a segment action plan a CRM team can use straight away
- **Unsupervised learning:** k-means on log-transformed, standardised features, k chosen by silhouette score, agreement with RFM measured by adjusted Rand index
- **Market-basket analysis:** Apriori written from first principles (checked against brute force), with support, confidence, lift, leverage and conviction
- **Statistical rigour:** hypergeometric significance tests with Benjamini-Hochberg false-discovery control, plus a test that drops multi-item rules that add nothing over simpler ones
- **Validation:** a forward hold-out test showing segments built on past data rank customers' next-90-day behaviour
- **Data cleaning:** an auditable cleaning log (duplicates, guest checkouts, returns, non-product lines) that reconciles line by line

## ✨ Features

- Seeded generator: 4,000 customers, 8.5k orders, 20k order lines, seasonal demand and planted product affinities
- Cleaning step that counts every removed line and checks `raw = removed + sales + returns`
- RFM table, scores, `rfm_cell`, named segments and a segment summary with a recommended action for each
- Revenue concentration: top-10%/top-20% share, Gini coefficient, Lorenz curve
- Hold-out evaluation: segments at a cutoff vs repurchase rate and revenue in the following 90 days
- K-means clusters with profiles and comparison to RFM
- Association rules with p-values, q-values and an `actionable` flag; a `recommend` command for next-best products
- Five charts, five CSV tables and `summary.json` from one command
- 38 pytest tests, 99% coverage

## 🏛 Architecture

```mermaid
flowchart LR
  G[data_generator<br/>seeded order lines] --> C[cleaning<br/>dedupe, guests, returns, non-product]
  C --> R[rfm<br/>scores, segments, concentration]
  C --> B[basket<br/>Apriori, rules, significance tests]
  R --> K[clustering<br/>k-means vs RFM]
  C --> H[hold-out<br/>segments at cutoff vs next 90 days]
  R & B & K & H --> P[report]
  P --> O[output/*.csv + summary.json]
  P --> F[docs/figures/*.png]
```

Design decisions, data dictionaries and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/homeware-customer-segmentation
pip install -e .
homeware-segmentation analyse --figures docs/figures
```

No data download is needed: the order book is generated (seed 42) on each run. To analyse your own export, pass `--input orders.csv` with the columns in the [data dictionary](docs/ARCHITECTURE.md#data-dictionary-raw-order-lines). A 300-line preview is in [`data/sample_orders.csv`](data/sample_orders.csv).

## 📟 Example output

Real output from `homeware-segmentation analyse` (full file: [docs/sample_output.txt](docs/sample_output.txt)):

```text
Homeware customer segmentation  (as of 2026-12-01)
================================================================
Raw lines 20,269: removed 168 duplicates, 2,656 postage/test, 510 guest-checkout lines (£15,590 unattributable)
Returns: 627 lines, £20,385 netted off customer revenue  | reconciles: True
Customers 3,940 | orders 8,506 | net revenue £490,106
Top 20% of customers = 62.7% of revenue (Gini 0.59)

Segment                Customers  Cust %   Rev %    Avg £
Champions                    609   15.5%   40.9%      329
Loyal Customers              662   16.8%   27.1%      201
Potential Loyalists          428   10.9%    5.0%       58
New Customers                 46    1.2%    0.5%       52
Promising                    147    3.7%    1.3%       43
Need Attention               171    4.3%    2.0%       59
About to Sleep               301    7.6%    2.7%       45
Can't Lose Them               73    1.9%    3.6%      239
At Risk                      613   15.6%    9.3%       74
Hibernating                  890   22.6%    7.6%       42

Hold-out: segments built at 2026-09-02, next 90 days (base repurchase 15.9%)
  Champions               42.7%  lift 2.68x
  Loyal Customers         24.5%  lift 1.53x
  ...
  At Risk                  4.4%  lift 0.28x
  Hibernating              3.5%  lift 0.22x

K-means: k=3 (silhouette k3=0.37, k4=0.36, k5=0.32, k6=0.32), adjusted Rand vs RFM = 0.23
  Cluster 1: 571 customers, 47% of revenue, avg £405, 5.6 orders, last order 49 days ago (mostly Champions)
  Cluster 2: 1,232 customers, 37% of revenue, avg £145, 2.5 orders, last order 272 days ago (mostly Loyal Customers)
  Cluster 3: 2,137 customers, 16% of revenue, avg £37, 1.1 orders, last order 397 days ago (mostly Hibernating)

Basket rules: 120 tested, 49 significant after BH correction, 43 actionable (beat their simpler sub-rules)
  Stoneware Pasta Bowl + Stoneware Side Plate -> Stoneware Dinner Plate: lift 12.7x, confidence 89%
  Cotton Fitted Sheet + Linen Pillowcase Pair -> Linen Duvet Cover Double: lift 12.0x, confidence 82%
  Cotton Bath Mat + Turkish Hand Towel -> Turkish Bath Towel: lift 9.9x, confidence 79%
  Ceramic Table Lamp -> LED Filament Bulb: lift 6.9x, confidence 50%
```

```text
$ homeware-segmentation recommend "Linen Duvet Cover Double" "Glass Cafetiere 8 Cup"
Linen Pillowcase Pair
Stoneware Mug
Cotton Fitted Sheet
```

| Does the segmentation predict the future? | Average value across the R x F grid |
|---|---|
| ![Hold-out repurchase](docs/figures/3_holdout_repurchase.png) | ![RF heatmap](docs/figures/2_rf_heatmap.png) |

| Which products sell together? | How concentrated is revenue? |
|---|---|
| ![Association rules](docs/figures/4_association_rules.png) | ![Lorenz curve](docs/figures/5_revenue_concentration.png) |

## 💡 Key insights

1. **Revenue is concentrated.** The top 20% of customers bring in **62.7%** of net revenue (Gini 0.59). Champions and Loyal Customers are **32%** of customers but **68%** of revenue.
2. **The segments predict who buys next.** Segments built on data up to 2 September 2026 ranked the following 90 days correctly at both ends: **42.7%** of Champions ordered again (2.7x the 15.9% base rate), against **4.4%** of At Risk and **3.5%** of Hibernating customers. Taken together, 31% of Champions and Loyal Customers bought again against 3.9% of At Risk and Hibernating customers: about 8x as many buyers per email.
3. **There is a small, valuable win-back group.** The 73 "Can't Lose Them" customers averaged **£239** each (more than Loyal Customers at £201) but have not ordered for about 14 months, and only 7% came back unprompted. That is £17.4k of past revenue worth a personal win-back approach rather than a generic email.
4. **Five bundles stand out.** After correcting for 120 tests, 43 rules are actionable. The strongest are dinner sets (pasta bowl + side plate → dinner plate, 89% confidence, 12.7x lift), bed sets (fitted sheet + pillowcases → duvet cover, 82%), bath sets (bath mat + hand towel → bath towel, 79%), lamp → bulb (50%) and cafetière → mugs (55%). These are ready-made bundles and "complete the set" prompts.
5. **K-means finds a simpler structure than the 10 RFM segments.** The best silhouette is at k = 3 (active high-value, lapsed mid-value, one-time low-value) and agreement with RFM is low (ARI 0.23). The 10 named segments are better for campaign targeting; the 3 clusters are better for a board-level view.

**Recommendations:** move to segment-based email (reward Champions, cross-sell to Loyal Customers using the basket rules, run a personal win-back for Can't Lose Them, and suppress Hibernating customers from paid media); launch the dinner, bed and bath sets as bundles; add "frequently bought together" to product pages using `recommend`; and measure the first campaign with a randomised hold-out group, because the hold-out test here shows the segments rank customers well but does not measure what a campaign adds.

## 🧰 Usage

| Command | What it does |
|---|---|
| `homeware-segmentation analyse` | Full analysis on generated data; tables and `summary.json` to `output/` |
| `homeware-segmentation analyse --figures docs/figures` | Also writes the five chart PNGs |
| `homeware-segmentation analyse --input orders.csv` | Analyse your own order export |
| `homeware-segmentation analyse --customers 10000 --seed 1 --holdout-days 60` | Different book size, seed or hold-out window |
| `homeware-segmentation generate --out output/orders.csv` | Write the synthetic order lines to CSV |
| `homeware-segmentation recommend "Ceramic Table Lamp"` | Next-best products for a basket |
| `python -m homeware_segmentation ...` | Same commands without the console script |

## 🗂 Project structure

```text
homeware-customer-segmentation/
├── src/homeware_segmentation/
│   ├── __init__.py
│   ├── __main__.py         # python -m homeware_segmentation
│   ├── cli.py              # generate / analyse / recommend
│   ├── data_generator.py   # seeded customers, orders, affinities, data-quality noise
│   ├── cleaning.py         # cleaning rules + reconciling CleaningReport
│   ├── rfm.py              # RFM, segments, concentration, hold-out evaluation
│   ├── clustering.py       # k-means, silhouette, ARI vs RFM
│   ├── basket.py           # Apriori, rules, hypergeometric + BH, recommend
│   ├── charts.py           # matplotlib (Agg) figures
│   └── report.py           # pipeline, console summary, CSV/JSON outputs
├── tests/                  # 38 pytest tests
├── data/sample_orders.csv  # 300-line preview of the raw export
├── docs/
│   ├── ARCHITECTURE.md     # design decisions, data dictionaries, limitations
│   ├── figures/            # generated charts
│   ├── sample_output.txt   # captured console output
│   └── summary.json        # captured headline numbers
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🛠 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest            # 38 tests, 99% coverage
```

## 📄 License

MIT. See [LICENSE](LICENSE).

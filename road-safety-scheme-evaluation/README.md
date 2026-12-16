# 🚦 Did the Road Safety Schemes Work?

A council spends £27.5m on 120 accident blackspots. Collisions there fall by 40%, and the press release writes itself. This analysis shows that most of the fall would have happened anyway: the sites were chosen after a bad run of luck. The schemes cut collisions by about **15%**, and one of the five types shows no benefit at all.

![Change in collisions by method. At 120 sites with a scheme: -40%, -29% and -15%. At 60 sites where nothing was built: -36%, -24% and -1%](docs/headline.png)

## 🏛 Architecture

```mermaid
flowchart LR
    R[Raw exports<br/>collisions, casualties,<br/>traffic, sites, schemes] --> C[clean<br/>repair, de-duplicate,<br/>match to sites]
    C --> P[Panel<br/>24,000 site-years]
    P --> M[model<br/>hidden risk per site]
    M --> E[evaluate<br/>three methods + placebo]
    E --> V[economics]
    P --> S[severity<br/>recording change]
    M --> N[screening<br/>where next]
    E --> W[Findings and charts]
    V --> W
    S --> W
    N --> W
    G[simulate<br/>200 invented counties] --> X[Which method<br/>is right?]
    M --> G
```

Method, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Full results: [reports/findings.md](reports/findings.md).

**Role focus:** Data Analyst · **Stack:** Python, pandas, NumPy, SciPy (maximum likelihood, k-d tree), matplotlib, pytest + Hypothesis

## 🧩 The problem

Councils treat the sites with the worst recent record. Some of those sites are dangerous. Others are ordinary sites that had a bad three years, and they get better whether or not anything is built. This is **regression to the mean**. A simple before-and-after count gives the scheme credit for it.

The questions a transport team needs answered:

1. How many collisions did the schemes really prevent?
2. Which types are worth building again?
3. Did serious injuries fall, given that the police changed how they record them?
4. Where should the next schemes go?

## 📊 Key insights

**1. The schemes worked, but less than half as well as the simple count says.**

| Method | Change | 95% interval |
|---|---:|---:|
| Before and after | -40% | -43% to -37% |
| Allowing for the county's trend | -29% | -33% to -25% |
| Empirical Bayes | **-15%** | -20% to -10% |

**2. A placebo shows why.** Take the 60 worst sites that got nothing. They "improve" by 36%. Empirical Bayes puts them at -1%, which is the right answer.

![Collisions per year at the worst untreated sites fall sharply right after the years used to pick them](docs/placebo_years.png)

**3. Three types clearly work. The speed-activated signs do not show it.**

| Scheme | Sites | Before and after | Empirical Bayes | 95% interval | Back for each £1 |
|---|---:|---:|---:|---:|---:|
| Junction redesign | 28 | -49% | -26% | -35% to -17% | £1.60 |
| Signal upgrade | 26 | -44% | -25% | -33% to -16% | £5.50 |
| Pedestrian crossing | 37 | -40% | -14% | -22% to -5% | £4.00 |
| Speed cameras | 5 | -46% | -8% | -33% to +25% | £1.30 |
| Speed-activated sign | 24 | -27% | +5% | -6% to +18% | none shown |

![Benefit minus cost by type of scheme, by both methods](docs/value.png)

**4. "Serious injuries" needs care.** The share of collisions recorded as fatal or serious jumped from 17.2% to 22.3% in 2021, at sites where nothing was built, because the recording system changed. That step hides about half of the fall at treated sites: -16% as recorded, -34% on one basis. Neither figure allows for how the sites were chosen.

![Share of collisions recorded as fatal or serious, by year](docs/severity.png)

### What I would recommend

* **Build more signal upgrades and crossings.** They return about £5.50 and £4.00 for each £1.
* **Pause the speed-activated signs.** The simple count says they cut collisions by 27%. There is no evidence that they do.
* **Don't judge the cameras yet.** Five sites are too few to tell.
* **Be picky about junction redesigns.** They cut collisions by the largest share, but cost so much that the range starts at about break-even.
* **Report empirical Bayes figures in business cases.** The [next 20 sites](reports/next_sites.csv) are ranked by collisions above what is normal for such a site.

## ✨ Does the method deserve the trust?

The county is invented, so the true effects are known. The analysis never reads them, and a test checks that. I ran all the methods on 200 such counties:

| Method | Average error, points | 95% interval contains the truth |
|---|---:|---:|
| Before and after | -25.0 | 0% |
| Allowing for the trend | -13.3 | 0% |
| Empirical Bayes, fitted without treated sites (a common shortcut) | +2.9 | 70% |
| Empirical Bayes, as used here | **-0.2** | 92.5% |

![Errors of each method over 200 invented counties](docs/validation.png)

The intervals are slightly too narrow: 92.5%, not 95%. The likely reason is in the architecture notes.

One result was less exciting than I hoped. For choosing the next 60 sites, empirical Bayes barely beats the simple record: its list had 538 later collisions, against 527. Its forecast was much better, though: 566 expected, where the simple record promised 723.

![Sites with a bad record do better than that record suggests, and the empirical Bayes forecast follows what happened](docs/what_next.png)

## 🚀 Quick start

```bash
pip install -e ".[dev]"
road-safety generate               # about 36,000 messy collision reports, under a second
road-safety report                 # cleans, analyses, writes reports/ and docs/
road-safety validate --worlds 200  # about 20 seconds
```

## 🏗 Project structure

```text
src/road_safety_scheme_evaluation/
  generate.py    the invented county and its faulty exports
  clean.py       repairs, duplicates, matching by coordinates, with a log of every step
  model.py       collision model with a hidden risk per site, fitted by maximum likelihood
  evaluate.py    the three methods and the placebo test
  severity.py    the change in recording
  economics.py   value for money over ten years
  screening.py   where to build next, checked on later years
  simulate.py    marks the methods where the truth is known
  report.py, charts.py, cli.py
reports/         findings and tables from the last run
```

## 🎯 Skills demonstrated

* Spotting the trap in the question, and proving it with a placebo test
* Statistics beyond a library call: likelihood with an analytic gradient, checked against SciPy's negative binomial
* Cleaning real-world faults: re-sent reports, two date styles, swapped coordinates, slipped decimal points
* Turning an estimate into pounds, with a range, and a recommendation a manager can act on
* Reporting what did not work out, next to what did

## 🧪 Running tests

```bash
pytest -q
ruff check . && ruff format --check .
```

37 tests, including a property-based test and checks that the model recovers the numbers the county was built from.

## Data

All data is synthetic. Marrowshire is not a real county. Collision values are rounded assumptions in the region of those the Department for Transport publishes, not official figures. The five effects are assumptions too, so nothing here is evidence about real schemes.

## 📄 License

MIT

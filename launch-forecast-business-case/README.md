# 🚀 Launch Forecast & Business Case: a New Epilepsy Therapy in the UK and Ireland

Should a company launch a new add-on epilepsy therapy in the UK and Ireland, and what is it worth? This is
the patient-based forecast and business case a commercial team builds to answer that. It covers the
epidemiology funnel, when each market opens (NICE, SMC, Wales, Northern Ireland, HSE), uptake to peak, price
and loss of exclusivity, the P&L and NPV, and how far to trust the answer: scenarios, a tornado chart,
Monte Carlo simulation and the break-even point.

The product, **HX-201**, is fictional. Epidemiology comes from public figures, and the loss-of-exclusivity
assumption comes from real NHS data in the [market insights project](../nhs-epilepsy-market-insights/).

![NPV tornado](docs/images/tornado.png)

## 📌 Recommendation

From [docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md), generated from the model:

**Proceed, with two conditions.** Base case NPV **£9.9m** (IRR 28%, payback 2031), positive in **94%** of
5,000 Monte Carlo runs (P10 £1.1m, P50 £8.3m, P90 £17.0m). Low case −£5.2m, high case £33.6m.

1. **Make peak share the launch KPI.** It is the biggest driver, and the launch breaks even at a peak share
   of **3.5%** against a base of 6%.
2. **Invest early in market access.** A 12-month reimbursement delay everywhere cuts the NPV to £4.9m.

| | Low | Base | High |
|---|---:|---:|---:|
| Peak revenue | £3.6m | £8.1m | £14.0m |
| NPV at 8% | −£5.2m | £9.9m | £33.6m |
| Payback | not within 10 years | 2031 | 2030 |

| | |
|---|---|
| ![Patient funnel](docs/images/funnel.png) | ![Revenue by market](docs/images/revenue.png) |

![Monte Carlo](docs/images/monte_carlo.png)

## 🧮 How the forecast works

```mermaid
flowchart LR
    EPI[People with epilepsy<br/>UK 604k · Ireland 45k] --> F[Focal 60%] --> T[On medicines 85%] --> DR[Drug-resistant 30%] --> E[Eligible for add-on 70%]
    E --> A[Addressable<br/>69,508]
    ACC[Access timing<br/>NICE 6m · SMC/Wales/NI 9m · HSE 18m] --> U
    A --> U[S-curve uptake<br/>to 6% peak in 5 years]
    U --> R[Revenue<br/>× annual cost × persistence<br/>× 30% after LOE]
    R --> PL[P&L: COGS, launch, field force,<br/>medical, marketing]
    PL --> NPV[NPV, IRR, payback]
    NPV --> S[Scenarios · tornado ·<br/>Monte Carlo · break-even]
```

Every input, value and source is in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).

## 📗 The Excel model

[model/hx201_launch_forecast.xlsx](model/hx201_launch_forecast.xlsx) is the forecast in **live formulas**:

| Sheet | What it holds |
|---|---|
| Inputs | Every assumption with low, base and high values (yellow cells), a source note, and a **scenario switch** (C3) |
| P&L | Revenue to net cash flow by year, cumulative cash, and the results: NPV, peak revenue, peak patients, payback |
| Markets | People with epilepsy, access month (shifted by the scenario), addressable patients, cost per patient |
| Forecast | Patients and revenue by market and year, from the S-curve formula |

Change a yellow cell and everything recalculates. The tests recalculate the workbook for all three scenarios
and check NPV, peak revenue, peak patients and payback against the Python model, to the penny.

## 🗂 Deliverables

| Deliverable | Where |
|---|---|
| Business case with recommendation | [docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md) |
| Excel forecast model (formulas, scenario switch) | [model/hx201_launch_forecast.xlsx](model/hx201_launch_forecast.xlsx) |
| Assumptions and sources | [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) |
| Risk register and stage gates | [docs/RISKS.md](docs/RISKS.md) |
| Charts | [docs/images/](docs/images/) |
| Interview notes | [docs/INTERVIEW.md](docs/INTERVIEW.md) |

## 🚀 Run it

```bash
pip install -e ".[dev]"
launch-forecast scenarios   # low / base / high in one line each
launch-forecast build       # Excel model, charts and business case
pytest                      # 14 tests, including the Excel model against Python for every scenario
```

## ⚠️ Limits

- HX-201, its price and its costs are invented; the epidemiology is rounded public figures and should be
  validated with real-world data before any decision.
- Annual model: no monthly phasing or stock-building at launch.
- One price per market; no confidential discount modelling beyond the net price assumption.
- Competitor launches are reflected only through the peak-share range, not modelled explicitly.

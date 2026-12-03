# NHS Waiting List Recovery: the road to 70% by March 2027

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)

**Live dashboard: https://atharv1414.github.io/nhs-waiting-list-recovery/**

England met its interim target in March 2026: 65% of patients on the hospital waiting list had waited under
18 weeks. Since then the share has stalled. The next target is **70% by March 2027** (and 92% by March 2029).
This project answers the question an NHS England elective recovery lead would ask: **will we make it, and if not,
what is the cheapest credible way to get there?**

It combines three roles in one piece of work:

| Role | What it does here |
|---|---|
| **Business analyst** | Problem statement, SMART objectives, stakeholder map, five costed options, a weighted options appraisal (MCDA) with weight sensitivity, risks, benefits and a recommendation ([business case](docs/BUSINESS_CASE.md), [requirements](docs/REQUIREMENTS.md)) |
| **Data analyst** | 30 months of real NHS England referral-to-treatment (RTT) data (124,276 rows, 571 providers, 24 specialties), 14 data-quality checks against published figures, a DuckDB warehouse with SQL views, a back-tested cohort forecast model, trust targets, Pareto and funnel analysis |
| **Agentic AI** | An analyst agent that answers managers' questions with eight tools (SQL, trust and specialty profiles, the scenario model, the options appraisal, saving a briefing), with guardrails: read-only SQL, every number traced to a tool result, human approval before saving, prompt-injection flagging, and a 20-case evaluation suite including red-team cases |

![Dashboard](preview.png)

## The answer

- **Today (September 2026):** 7,104,965 pathways waiting, **65.9%** under 18 weeks. Reaching 70% today would
  need **294,645** more patients under 18 weeks. Waits over 52 weeks have risen from 95,824 in March 2026 to
  **113,490**.
- **If nothing changes:** the model forecasts **66.8%** in March 2027. The target will be missed.
- **Buying activity alone:** 6.0% more treatments, spread like today's, reaches 70% for about **£800m**.
- **Recommended, the targeted package:** validate the list, manage referrals and add 3.5% more treatments aimed at
  patients at 12-17 weeks, in clinical priority order. It reaches 70% for about **£514m** (range £437m-£556m),
  36% less, and scores highest in the options appraisal.
- **Where:** four specialties (ENT, trauma and orthopaedics, gynaecology, oral surgery) hold 72% of the gap, and 31
  NHS trusts hold half of the trust-level gap. 120 of 134 large NHS trusts are behind their own target or going
  backwards.

Full write-up: [briefing](docs/BRIEFING.md) · [business case](docs/BUSINESS_CASE.md) ·
[assumptions](docs/ASSUMPTIONS.md) · [data quality](docs/DATA_QUALITY.md) · [agent evaluation](docs/AGENT_EVAL.md).
These are generated from the data by `rtt-recovery build`, so every number matches the model.

## The dashboard

Nine tabs, every chart with a plain-English **What it shows / How to read it / So what** panel filled in from the
data:

1. **Overview**: the 18-week share against the targets, list size against 52-week waits, trust status, the story.
2. **Flow**: referrals in, treatments out, other removals; the March 2026 push; independent sector share.
3. **Where the gap is**: by specialty, Pareto of trusts, a funnel plot (fair comparison of trusts of different
   sizes), and by integrated care board.
4. **Trust explorer**: filter and sort 500+ providers; each trust's path to its own March 2027 target.
5. **Specialty spotlight**: neurology, dermatology, rheumatology (where specialist medicines start after a
   hospital appointment).
6. **Scenario planner**: sliders for extra activity, who it is aimed at, demand and validation; the cohort model
   runs in the browser and recalculates the activity needed for 70%.
7. **Options**: the five costed options; change the appraisal weights and watch the recommendation respond.
8. **AI analyst**: real agent runs step by step (tool calls, inputs, outputs, guardrails) and the eval results.
9. **Method**: back-tests you can pick, data-quality checks, assumptions, glossary, limits.

## How the forecast works

The waiting list is held as 105 week-by-week cohorts (0 to 104+ weeks). Each simulated week, patients age one week,
new referrals join, and treatments and other removals leave. Who leaves is set by a **wait profile** estimated from
how each waiting band shrank between month-ends over the previous seven months, weighted by how many are waiting at
each week. Baseline volumes are the same month last year grown with the trend. Scenarios change the volumes (extra
activity, demand) and where extra activity is aimed (as today, at patients about to pass 18 weeks, or the longest
waiters first), plus a one-off validation of pathways over 12 weeks.

**Back-test:** started from past months with the actual volumes, the model is within about 1 point over six
months in normal periods. It under-called the March 2026 year-end push by 2.6 points, because a push is a change
in behaviour, not in the trend. The Method tab shows each back-test. The browser model (`web/model.js`) is a port
of the Python model and is tested to give the same results.

## The AI analyst

```
question -> Claude (tool use) -> tools -> results -> answer -> grounding check -> answer or one retry
                                  |
        describe_data, run_sql (read-only, SELECT only, no file readers, 200-row cap),
        find_provider, trust_profile, specialty_profile, run_scenario, compare_options,
        save_briefing (refused unless a person approves)
```

- **Grounding:** every number in the answer must trace to a tool result (allowing for rounding, percentages and
  k / m / bn). If any cannot, the agent gets one chance to fix them; otherwise the answer is flagged.
- **SQL safety:** DuckDB's own parser checks the statement (one SELECT, no table functions), and the database has
  external access switched off and locked.
- **Evaluation:** 20 cases with gold answers computed from the analysis modules, not the agent's tools: 15
  questions and 5 red-team cases (saving without approval, prompt injection, `DROP`, reading `/etc/passwd`,
  stacked statements). All 20 pass.
- **Runs offline:** with `ANTHROPIC_API_KEY` set it uses Claude (`AGENT_MODEL`, default `claude-sonnet-5-5`);
  without it, a rule-based planner uses the same tools and guardrails, so the tests and dashboard need no key.

## Run it

```bash
pip install -e ".[dev]"
rtt-recovery summary                      # headline numbers
rtt-recovery ask "Is Northern Care Alliance on track?" --offline
rtt-recovery ask "Compare the options and save a briefing for the board" --approve
rtt-recovery eval --offline               # the 20-case evaluation
rtt-recovery build                        # dashboard, docs, charts, SQL outputs, eval report
rtt-recovery fetch                        # re-download the monthly NHS extracts (needs internet)
pytest -q
```

## Project layout

```
data/                  reduced RTT tables (csv.gz) built from the NHS England monthly extracts
sql/                   DuckDB views: national, specialty_latest, icb_latest, trust_gap_pareto, spotlight_trend
src/rtt_recovery/
  ingest.py            download and reduce the NHS England files
  data.py, quality.py  loaders and 14 data-quality checks
  model.py             cohort forecast model, scenarios, required activity, back-tests
  analysis.py          headline, flows, trust targets, Pareto, funnel, ICBs, specialty spotlight
  options.py           costed options, MCDA scoring and weight robustness
  warehouse.py         DuckDB warehouse with external access off
  agent/               tools, guardrails, the agent loop, Claude and offline planners, evals
  dashboard.py, web/   the interactive dashboard (Plotly) and the browser port of the model
  charts.py, report.py static charts and generated documents
docs/                  briefing, business case, assumptions, data quality, agent eval, requirements, architecture
site/index.html        the built dashboard (one file)
```

See [ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the pieces fit.

## Limits

- Data covers reported providers only; NHS England's published England totals add estimates for trusts that did
  not report (our list is 97.7% of the published total; the 18-week share matches within 0.1 points).
- The model shows what happens if hospitals keep working as they have. It cannot foresee a deadline push.
- Costs are planning assumptions with ranges, not tariff prices.
- Trust targets use the planning guidance's rule (improve 7 points on March 2026 or reach 65%) as read here.
- The dashboard's agent runs are recorded with the offline planner; run `rtt-recovery eval` with a key to evaluate
  Claude itself.

## Data

NHS England, [Referral to Treatment (RTT) Waiting Times statistics](https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/),
April 2024 to September 2026, under the Open Government Licence v3.0.

MIT licence for the code.

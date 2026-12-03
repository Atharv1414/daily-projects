# Architecture

```
NHS England monthly RTT extracts (zip/csv, ~150 MB a month)
        |  ingest.py: keep England totals by provider x specialty, week bins nationally
        v
data/*.csv.gz  (provider_month, providers, national_bins)          quality.py: 14 checks, build stops on failure
        |
        +--> data.py (cached loaders) --> analysis.py   headline, flows, trust targets, Pareto, funnel, ICB, spotlight
        |                              --> model.py      cohort model, scenarios, required activity, back-tests
        |                              --> options.py    five costed options, MCDA, weight robustness
        |
        +--> warehouse.py: DuckDB in memory, tables + sql/*.sql views, external access off and locked
        |
        +--> agent/  tools.py  (8 tools over the modules above and the warehouse)
        |            guard.py  (SQL check, grounding, injection flag)
        |            llm.py    (Claude tool use, or the offline planner)
        |            loop.py   (ask -> tools -> answer -> grounding check -> one retry)
        |            evals.py  (20 cases, gold answers from analysis modules)
        |
        +--> dashboard.py + web/template.html + web/model.js  -->  site/index.html (one file, Plotly from a CDN)
        +--> report.py + charts.py                             -->  docs/*.md, docs/images/*.png
```

## Design decisions

| Decision | Why |
|---|---|
| Reduce the raw extracts to small csv.gz tables kept in the repo | The raw files are several GB; the reduced tables make the project reproducible offline and in CI. `rtt-recovery fetch` rebuilds them. |
| Cohort model with 105 week bins, not a time-series model | The target is about the *shape* of the list (how many are under 18 weeks), which depends on who is treated, not just how many. A cohort model can test aiming activity at different waits. |
| Wait profile from band survival between month-ends | Fitting exit rates per week was noisy; how each band shrinks month to month is stable and back-tests within about 1 point. |
| Port the model to JavaScript | The scenario planner recalculates live in the browser, with no server. Node tests check the port matches Python. |
| DuckDB with external access off | The agent can write any SELECT, but cannot read files or URLs, and cannot turn the setting back on. |
| Grounding check on every answer | Managers will quote the numbers. Any number the agent cannot trace to a tool result is sent back once to fix, then flagged. |
| Approval gate on saving | Writing a briefing is the agent's only side effect; it is refused unless a person approves. |
| Gold answers from the analysis modules | An eval that used the agent's own tools to compute the expected answer would hide tool bugs. |
| Offline planner | The tests, the dashboard and CI run without an API key; the same tools and guardrails are exercised. |
| Generated docs, tested for freshness | Every number in the briefing and business case comes from the model, and a test fails if they are stale. |

## Testing

`pytest` runs data checks, model properties (conservation of patients, back-test accuracy, monotonic response to
activity), analysis-vs-SQL parity, options and robustness, the agent (guardrails, approval, injection, evals), the
JavaScript model's parity with Python, and that the dashboard and docs are up to date.

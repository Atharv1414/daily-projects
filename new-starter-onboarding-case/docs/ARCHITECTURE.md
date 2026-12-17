# Architecture

```mermaid
flowchart TB
    subgraph Evidence
      D[datagen] --> C[cleaning] --> M[mining] --> O[outcomes]
    end
    subgraph Options
      S1[simulation: CURRENT] --> K{calibrated to the log?}
      S2[simulation: FUTURE]
    end
    M --> K
    O --> F[finance]
    S1 --> F
    S2 --> F
    F --> R[report]
    A[artefacts] --> R
```

## Decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Process mining | pandas implementations of variants, the directly-follows graph, conformance and stage times | pm4py | Every metric is a few lines that a reviewer can read and test on a three-case log. pm4py is heavy and would hide the definitions. For alpha-miner or Petri-net discovery I would use it. |
| Withdrawal effect | discrete-time hazard on person-weeks | logistic regression of "withdrew" on total wait | A withdrawal ends the wait early, so withdrawers look as if they waited *less*. The naive model gave an odds ratio below 1, the wrong sign. The hazard model asks the right question: of those still waiting in week *w*, who left? |
| Attrition effect | logistic regression adjusted for role and region, plus the raw comparison with a CI | a causal claim | The data is observational. The adjusted odds ratio is reported as an association, and the caveats recommend a randomised pilot by region. |
| Future-state evidence | a discrete-event simulation calibrated on the current state | applying vendor percentages to the baseline | Parallel checks don't add up linearly: the start date is set by whichever check finishes last. Only a model of the whole graph shows that digitising right-to-work alone barely moves the date, because the DBS is the critical path. |
| Simulation engine | about 150 lines on `heapq` | SimPy | One resource type (HR administrators) and one event loop. SimPy would add a dependency and hide the queue discipline. |
| HR capacity | 2 administrators working 7.5 hours a day, FIFO | unlimited capacity | With unlimited capacity, admin waits disappear and the current state looks faster than the log. Capacity is what makes September and January slow. |
| Benefits | four separate lines, with a cash-only NPV | one blended "efficiency" figure | Finance won't bank released hours unless a post or a temp budget goes. Showing both NPVs answers that question before it is asked. |
| Uncertainty | tornado (one at a time), scenarios (coherent stories) and Monte Carlo (joint) | a single point estimate | Each answers a different question: which input to firm up, what a bad year looks like, and how likely a loss is. |
| Artefacts | Python data with tests, rendered to Markdown | hand-written documents | The RACI rule test (one A, at least one R per row) caught a real gap during development. |

## Calibration

The current-state simulation matches the mined median (22 days). Its 90th percentile (41 days against 34) is slower than the log, and its day-one readiness (61% against 52%) higher. A slower tail would overstate the time benefit slightly; higher readiness understates the readiness benefit. The two partly cancel. The test suite pins the median within ±3 days and readiness within ±12 points, so a change to the model that breaks calibration fails the build.

## Limitations and next steps

- The log is synthetic. The pipeline is written to rerun on a real HRIS export: the only schema it needs is `case_id, activity, timestamp, resource` plus a hires table.
- DBS turnaround is treated as fixed. The DBS Update Service for transferring staff could shorten it, and is worth a separate analysis.
- Withdrawal hazard depends only on week and role. Pay rate and local labour market tightness would matter in reality.
- The Monte Carlo draws inputs independently. Hiring volume and re-recruitment cost probably move together in a tight labour market.

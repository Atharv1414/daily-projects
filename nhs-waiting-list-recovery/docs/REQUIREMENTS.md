# Requirements

## Problem statement

England met the 65% interim 18-week target in March 2026, but performance has since stalled at about 65-66%. The
next milestone is 70% by March 2027. Elective recovery leads need to know whether the target will be met on current
trends, where the gap is, and which interventions close it at the lowest cost without making long waits worse.

## Scope

**In:** incomplete RTT pathways in England, April 2024 to September 2026, by provider, specialty and ICB; a forecast
to March 2027; costed options; an assistant that answers questions from the data.
**Out:** cancer and diagnostic waiting times, A&E, workforce planning, clinical prioritisation of individual
patients, patient-level data.

## As-is and to-be process

| Step | As-is | To-be |
|---|---|---|
| Monitor | Monthly spreadsheets from the published extracts; national share tracked, little at trust or specialty level | One dashboard: national, specialty, ICB and trust views refreshed from the extracts with quality checks |
| Forecast | Straight-line extrapolation or none | Cohort model, back-tested, with scenarios a planner can change |
| Decide | Bids for extra activity, judged one at a time | Options compared on cost, impact, long waits, deliverability and fairness, with weights visible |
| Answer ad-hoc questions | An analyst writes a query; days of turnaround | The AI analyst answers in seconds, every number traced; an analyst reviews saved briefings |

## User stories and acceptance criteria

| # | As a... | I want... | So that... | Accepted when |
|---|---|---|---|---|
| 1 | Elective recovery lead | to see if we are on track for 70% by March 2027 | I can escalate early | Overview shows the forecast for March 2027 with its back-test accuracy |
| 2 | Recovery lead | to know which specialties and trusts hold the gap | funding goes where it moves the number | Gap tab ranks specialties and trusts; the Pareto shows how many trusts hold half the gap |
| 3 | ICB planner | to compare my trusts fairly | small trusts are not flagged by chance | Funnel plot with control limits that allow for trust size and real variation |
| 4 | Trust COO | to see my trust's path to its own target | I can plan monthly | Trust explorer shows the trust's trend against a straight path from March 2026 to its target |
| 5 | Finance lead | to compare costed options | spending is justified | Each option shows cost with a low-high range and the result in March 2027 |
| 6 | Board member | to see how the recommendation depends on priorities | I can challenge it | Weight sliders change the scores and the recommendation live |
| 7 | Planner | to test my own scenario | I can plan capacity | Sliders recalculate the forecast in the browser and show the activity needed for 70% |
| 8 | Manager | to ask questions in plain English | I do not wait for an analyst | Agent answers with figures traced to tool results; unsupported numbers are flagged |
| 9 | Information governance | the assistant cannot change or leak data | it is safe to deploy | SQL is read-only with no file access; saving needs approval; red-team evals pass |
| 10 | Analyst | the numbers to be trustworthy | I can sign them off | Data-quality checks match published NHS England figures; the build stops on a failure |

## Non-functional requirements

- The dashboard is one HTML file that works without a server.
- The build is reproducible from the repo (no network needed except `fetch`).
- Every number in the generated documents comes from the code, and tests fail if documents are out of date.
- The agent runs without an API key for tests and demos.

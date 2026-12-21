# Business case: digital onboarding at Brindle Facilities Group

*Brindle Facilities Group is invented. Every figure below is computed by `onboarding-case build` from a seeded synthetic event log.*

## Executive summary

New starters wait a median **22 days** from accepting an offer to their first day, against HR's own standard of 14. Only **16%** start on time and **52%** arrive with kit, pay and system access ready. Over the 3,249 cases mined, **338 candidates withdrew** before starting (10.7%).

The cost of the delay shows up in two places. The chance a waiting candidate withdraws rises **1.52×** in odds for every extra week (95% CI 1.42–1.62). Starters who are not ready on day one are **1.72×** as likely, in odds, to leave within 90 days (95% CI 1.37–2.15, adjusting for role and region): 28.1% against 19.3%.

A simulation of the proposed digital process, calibrated to the mined log, cuts the median to **14 days** and raises day-one readiness to **84%**. Over five years at a 8% discount rate this is worth an **NPV of £1.01m** (IRR 98%, payback 15 months) on a year-0 outlay of £251k. Counting cash benefits only, leaving out released HR time, the NPV is **£705k**. Across 5,000 Monte Carlo draws the NPV is positive in **100%** of them (5th–95th percentile £290k to £1.03m).

**Recommendation: approve phase 1 (stories ONB-01 to ONB-04) for an October go-live, ahead of the January peak, and measure benefits against the baseline in this document at 6 and 12 months.**

## 1. Current state: what the event log shows

### Data and cleaning

| Rule | Rows affected |
|---|---:|
| Rows in the export | 44,342 |
| Activity names standardised (e.g. 'RTW check passed') | 2,466 |
| Dropped: no timestamp | 501 |
| Dropped: impossible timestamp (1970 clock reset, or after the extract) | 84 |
| Dropped: exact duplicate rows | 634 |
| Dropped: cases whose offer row was lost | 50 |
| Dropped: event dated before the offer | 0 |
| Rows kept | 42,508 |
| Cases kept | 3,249 |

### Process mining

- **2,182 distinct paths** through the process for 3,249 cases. The ten most common cover only 8% of cases: the work is a mesh of parallel checks finishing in different orders, not a line.
- **74%** of cases follow the documented order of steps. The commonest breach is "payroll set up before first day" failing in 20% of cases: people starting before they can be paid.
- **Biggest total wait: references**, median 5.9 days, p90 15.0 days.
- **What sets the start date:** the DBS check is the last clearance to finish for 46% of starters, references for 39%, the right-to-work check for 15%.

![Stage waits](charts/stage_waits.png)

![Days to start by role](charts/days_to_start.png)

Current-state process:

```mermaid
flowchart LR
    A[Offer accepted] --> B[HR admin types contract<br/>emails PDF]
    B --> C[Candidate prints, signs,<br/>scans back]
    C --> D[Book branch visit<br/>for right-to-work]
    D --> E{Documents OK?}
    E -- no, 7% --> D
    E -- yes --> F[Submit DBS<br/>and order kit]
    C --> G[Email referees,<br/>chase by phone]
    F --> H[DBS clears]
    G --> I[References back]
    H & I --> J[Set up payroll<br/>re-key details]
    J --> K[Book induction,<br/>move start date]
    C -.late, 20%.-> L[Ask IT for account]
    K --> M[First day]
```

### What the delay costs

Withdrawals are modelled as a weekly hazard: of the candidates still waiting in week *w*, how many withdrew that week. This avoids the bias of comparing withdrawers' shortened waits with starters' full ones.

![Withdrawal hazard](charts/withdrawal_hazard.png)

| 90-day attrition | Ready on day one | Not ready |
|---|---:|---:|
| Starters | 1,231 | 1,155 |
| Left within 90 days | 19.3% | 28.1% |

Difference 8.7 points (95% CI 5.3 to 12.1; χ² p = 7e-07). In the adjusted model, weeks of waiting have no clear separate effect on attrition (OR 0.99, 95% CI 0.89–1.09). It is arriving unready, not the wait itself, that drives early leavers.

![Attrition by readiness](charts/attrition_by_readiness.png)

## 2. Future state

```mermaid
flowchart LR
    A[Offer accepted] --> B[Contract generated<br/>e-signed on phone]
    A --> G[Referees emailed<br/>automatically]
    B --> D[Digital right-to-work<br/>certified IDSP]
    B --> K1[Kit ordered<br/>to site]
    B --> L[IT account<br/>requested]
    D --> F[DBS submitted<br/>same day]
    F --> H[DBS clears]
    G --> I[References back]
    D & I --> J[Payroll record<br/>created from data]
    H & I --> K[Induction booked,<br/>day-one checklist]
    K --> M[First day]
```

### Simulation

A discrete-event simulation runs a year of hires through each design, with HR administrators as a shared, capacity-limited resource and the external delays (candidates, referees, DBS, suppliers) drawn from distributions fitted to the log. The current-state model is checked against the log before the future state is trusted:

| Measure | Observed | Simulated current | Simulated future |
|---|---:|---:|---:|
| Median days to start | 22 | 22 | 14 |
| 90th percentile | 34 | 40 | 20 |
| Started within 14 days | 16% | 22% | 75% |
| Ready on day one | 52% | 60% | 84% |

The current-state model's median is equal to the log's; its readiness is higher than the log's and its 90th percentile higher than it. Where the model has more people ready than reality, the readiness benefit (the difference between the two designs) is if anything understated.

![Simulation](charts/simulation.png)

## 3. Financial case

Per hire, the future design avoids 7.3 withdrawals per 100 offers and 1.9 early leavers per 100 starters, recovers 0.41 billable days and releases 168 minutes of HR administrator time.

| Annual benefit at full adoption | £ |
|---|---:|
| Fewer candidates withdrawing | £139k |
| Fewer 90-day leavers | £92k |
| Billable days recovered | £111k |
| HR admin time released | £90k |
| **Total** | **£432k** |

| Year | Benefit | Cost | Net | Discounted | Cumulative |
|---:|---:|---:|---:|---:|---:|
| 0 | £0 | £251k | £-251k | £-251k | £-251k |
| 1 | £216k | £56k | £160k | £148k | £-91k |
| 2 | £389k | £56k | £333k | £286k | £242k |
| 3 | £432k | £56k | £376k | £299k | £619k |
| 4 | £432k | £56k | £376k | £277k | £995k |
| 5 | £432k | £56k | £376k | £256k | £1.37m |

![Cumulative cash](charts/cumulative_cash.png)

### Scenarios

| Scenario | NPV | IRR | Payback |
|---|---:|---:|---:|
| Pessimistic | £147k | 22% | 38 months |
| Base | £1.01m | 98% | 15 months |
| Optimistic | £1.37m | 139% | 10 months |

### Sensitivity and uncertainty

![Tornado](charts/tornado.png)

Benefit realisation and hiring volume dominate, so the benefits plan tracks both from month one.

![Monte Carlo](charts/monte_carlo.png)

## 4. Stakeholders and RACI

| Stakeholder | Interest | Influence | Needs |
|---|:---:|:---:|---|
| HR Director (sponsor) | 5 | 5 | Time to start and 90-day retention on the board pack |
| HR administrators | 5 | 2 | Less chasing and re-keying; no new system to babysit |
| Regional operations managers | 4 | 4 | Starters who can work, with kit, on the day promised |
| Recruiters | 4 | 3 | Fewer candidates lost between offer and start |
| Payroll | 3 | 3 | Clean starter data before the payroll cut-off |
| IT service desk | 2 | 2 | Requests early enough to build accounts |
| Compliance and vetting | 3 | 4 | Right-to-work and DBS evidence that survives a Home Office audit |
| Finance Director | 3 | 5 | A payback inside two years and cash benefits, not just hours |
| New starters | 5 | 1 | To know what happens next and be paid on time |

| Activity | HR Director | HR Ops lead | Business analyst | IT | Payroll | Compliance | Finance |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Approve business case and budget | A | R | C | I | I | C | C |
| Choose the onboarding platform | A | R | C | C | I | C | I |
| Configure digital right-to-work (IDSP) | I | A | C | R | I | C | I |
| Integrate with HRIS and payroll | I | A | C | R | R | I | I |
| Redesign the onboarding process | A | R | R | C | C | C | I |
| Train HR administrators and branches | I | A | R | I | I | C | I |
| Measure benefits after go-live | A | R | R | I | C | I | C |

## 5. Backlog

The prioritised backlog, with Gherkin acceptance criteria, is in [BACKLOG.md](BACKLOG.md).

| ID | Priority | Story |
|---|---|---|
| ONB-01 | Must | Digital contract and e-signature |
| ONB-02 | Must | Digital right-to-work check |
| ONB-03 | Must | Checks run in parallel |
| ONB-04 | Must | Day-one readiness checklist |
| ONB-05 | Should | Automatic payroll and IT set-up |
| ONB-06 | Should | Candidate progress page |
| ONB-07 | Could | Kit ordered at signature |
| ONB-08 | Won't (this phase) | Automated reference scoring |

## 6. Risks

| ID | Risk | L | I | Rating | Mitigation | Owner |
|---|---|:---:|:---:|---|---|---|
| R2 | HR administrators keep the old spreadsheet alongside the new system | 4 | 3 | High | Retire the tracker at go-live; dashboard replaces the weekly chase list | HR Ops lead |
| R3 | Payroll integration slips past the January hiring peak | 3 | 4 | High | Go live in October with a manual payroll export as fallback | IT |
| R5 | Benefits counted but not banked (released HR hours not redeployed) | 4 | 3 | High | Cash case excludes HR hours; agency HR temp budget removed in year 2 | Finance |
| R1 | Digital right-to-work used for documents IDVT can't cover (Home Office breach) | 2 | 5 | Medium | Document routing rules tested with Compliance; quarterly audit sample | Compliance |
| R6 | DBS turnaround, outside our control, stays the critical path | 4 | 2 | Medium | Book starts against DBS forecast; consider DBS Update Service for transfers | Compliance |
| R4 | Candidates without smartphones excluded | 2 | 3 | Medium | Branch kiosk and assisted route; measure completion by age band | HR Ops lead |
| R7 | Supplier kit lead time doesn't improve when ordered earlier | 3 | 2 | Medium | Site-held size stock for the five most common items | Operations |

## 7. Caveats

- The event log is synthetic. Effect sizes are what the generator planted, recovered honestly; a real deployment would rerun this pipeline on the HRIS export.
- Released HR time is only a saving if it is redeployed or a temporary post is removed, which is why the cash-only NPV is shown.
- The attrition effect is an association from observational data. The pilot should randomise the readiness checklist by region to confirm it.

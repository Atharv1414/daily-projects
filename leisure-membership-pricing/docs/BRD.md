# Business Requirements: Membership Pricing Review

*Corvane Leisure Trust (invented) · Business Analyst: Atharv Patil · Status: approved for analysis*

## 1. Problem statement

Corvane Leisure Trust runs six leisure centres for a council under a management contract. Energy
and pay costs in next year's budget leave a **£140k gap** that membership income has to close.
Three ideas are on the table, each with a supporter: roll out the July 2025 Standard price pilot,
raise everything, or do nothing because "the pilot drove members away". Separately, members at
Stanbury Cross are complaining about a full gym every weekday evening.

The trust needs an evidence-based pricing decision that the board can defend to members and the
council.

## 2. Objectives

| # | Objective | Measure |
|---|---|---|
| O1 | Close the funding gap | Extra membership income over 12 months ≥ £140k against holding prices |
| O2 | Keep gyms safe and pleasant | Busiest weekday hour at every centre ≤ 95% of fire-certificate capacity |
| O3 | Protect access for people on low incomes | Concession members fall by no more than 2% against holding prices |
| O4 | Settle the pilot argument | Pilot effect on churn and joiners, with an interval, that removes trust-wide trends |

The three decision criteria (O1 to O3) were agreed **before** any option was modelled, so the
analysis can't be tuned to favour one.

## 3. Scope

**In scope:** monthly membership prices for the four tiers at the six centres; membership churn,
joiners and tier changes; gym-floor crowding.

**Out of scope:** pay-as-you-go prices, swimming lessons, the café, contract renegotiation with the
council, and new tiers (noted as a follow-up).

## 4. Stakeholders

| Stakeholder | Interest | Influence | Engagement |
|---|---|---|---|
| Chief Executive | Balanced budget, reputation with the council | High | Decision maker: board paper |
| Finance Director | Income that can be relied on in the budget | High | Owns criterion O1; reviews the model |
| Head of Operations | Member numbers, crowding, staff complaints | High | Owns O2; sceptical of the pilot |
| Head of Membership | Churn and joiners | Medium | Owns the post-launch tracker |
| Council contract manager | Concessionary access in the contract | Medium | Owns O3; informed before launch |
| Members (and the members' forum) | Price, crowding, fairness | Medium | Consulted on wording; 30 days' notice |
| Centre managers | Implementing, explaining at reception | Low | Briefed with a script |

## 5. User stories and acceptance criteria

**US1: Pilot evaluation.** *As the Head of Operations, I want to know what the £3 pilot really did to
churn and joiners, so that I can stop arguing from anecdotes.*

```gherkin
Given monthly Standard churn and joiners at the three pilot and three other centres
When the pilot effect is estimated
Then it is the change at pilot centres relative to the change at the others (difference in differences)
And it is reported with a 95% interval
And the same method, run on a fake start date before the pilot, finds no effect (interval includes zero)
And a simple before-and-after figure is shown alongside so the difference can be explained
```

**US2: Elasticities for the model.** *As the Finance Director, I want the pilot turned into a
response to price, so that any option can be costed the same way.*

```gherkin
Given the pilot churn and joiner effects and the 8.3% price rise
When elasticities are calculated
Then churn, joiner and trade-down responses are given per 1% of price, each with its interval
And every option in the appraisal uses these same values
```

**US3: Crowding.** *As the Head of Operations, I want to see how full each gym is by hour, so that I
know whether crowding is trust-wide or local.*

```gherkin
Given a month of turnstile swipes by centre, tier and hour, and each gym's capacity
When utilisation is calculated
Then each centre's busiest weekday hour and its share of capacity are reported
And Off-Peak members show no visits between 16:00 and 20:00 on weekdays
```

**US4: Options appraisal.** *As the Chief Executive, I want every option judged against the same
criteria, so that the recommendation is defensible.*

```gherkin
Given five options including "hold prices"
When each is projected for 12 months
Then extra income, members, the busiest gym hour and concession members are reported for each
And each option is marked pass or fail against O1, O2 and O3
And the recommendation is the option that passes all three with the most income
And if none passes, the report says so rather than recommending the nearest miss
```

**US5: Confidence.** *As the Finance Director, I want to know how wrong the income figure could be,
so that I can decide how much of it to budget for.*

```gherkin
Given the recommended option, or the closest one if none passes
When each assumption is moved to the end of its range
Then the extra income at each end is shown (tornado)
And all three criteria are tested again at each end
And the churn elasticity at which the option earns nothing extra is reported
```

**US6: Data quality.** *As the analyst, I want every cleaning rule counted, so that a reviewer can
see what was removed and why.*

```gherkin
Given the raw CRM export
When it is cleaned
Then test accounts, duplicates, rows with no tier, unreadable dates and impossible dates are removed and counted
And spelling variants of centre and tier names are corrected and counted
And no rule silently drops a row
```

## 6. KPIs after launch

| KPI | Definition | Target | Owner | Frequency |
|---|---|---|---|---|
| Monthly churn by tier | Leavers in month ÷ members in month | Within 15% of projection | Head of Membership | Monthly |
| Membership income | Σ price × members | ≥ projection − 10% | Finance Director | Monthly |
| Peak utilisation | Busiest weekday hour ÷ capacity, by centre | ≤ 95% | Head of Operations | Monthly |
| Concession members | Active Concession spells | ≥ 98% of projection | Chief Executive | Quarterly |
| Trade-down rate | Standard → Off-Peak moves ÷ Standard members | Tracked (no target) | Head of Membership | Monthly |

## 7. Assumptions and constraints

- Price changes need 30 days' notice to members.
- The pilot is the only evidence on price response; untested tiers are assumed to respond like
  Standard, and this is stress-tested.
- Data: CRM export to June 2026, turnstile swipes for June 2026, the price list. All invented.

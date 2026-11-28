# Assumptions

Yellow cells on the **Inputs** sheet of `model/hx201_launch_forecast.xlsx`. Change the scenario switch
(Inputs!C3: 1 Low, 2 Base, 3 High) and every sheet recalculates.

## Epidemiology

| Input | Value | Source / reasoning | Confidence |
|---|---|---|---|
| People with epilepsy, UK | 604,000 (England 510k, Scotland 49k, Wales 28k, NI 17k) | "More than 600,000 people in the UK have epilepsy" (Epilepsy Action), split by each nation's share of the UK population (ONS mid-year estimates) | Medium: a rounded charity figure |
| People with epilepsy, Ireland | 45,000 | Epilepsy Ireland's published estimate | Medium |
| Focal epilepsy | 60% | Commonly cited share of adults with focal-onset seizures | Medium: varies with age mix |
| On anti-seizure medicines | 85% | Planning assumption | Low: validate with a GP database |
| Drug-resistant | 30% | About 1 in 3 people do not become seizure-free with medicines (Kwan & Brodie, *NEJM* 2000) | High |
| Eligible for an add-on | 70% | Excludes people on a surgery or device pathway (planning assumption) | Low: test with clinical advisers |

## Product, uptake and price (fictional product)

| Input | Low | Base | High | Note |
|---|---:|---:|---:|---|
| Peak share of addressable patients | 3.5% | 6% | 9% | The biggest driver. Analogs: newer add-on options |
| Years from access to peak | 6 | 5 | 4 | S-curve (smoothstep) |
| Persistence (paid share of a treated year) | 65% | 75% | 80% | Drop-out and gaps in therapy |
| Annual cost of treatment, UK | £2,300 | £2,600 | £2,800 | Net price after any confidential discount |
| Annual cost of treatment, Ireland | €2,750 | €3,100 | €3,300 | |
| Reimbursement delay vs plan | +6 months | 0 | −3 months | Applied to every market |
| Loss of exclusivity | 2035 | 2035 | 2035 | |
| Price fall at loss of exclusivity | 70% | 70% | 70% | Lacosamide's NHS cost per item fell 70% (market insights project) |

## Access timing (base plan, months after a January 2027 launch)

| Market | Body | Month |
|---|---|---:|
| England | NICE technology appraisal | 6 |
| Scotland | Scottish Medicines Consortium | 9 |
| Wales | Follows NICE (AWMSG) | 9 |
| Northern Ireland | Follows NICE | 9 |
| Ireland | HSE reimbursement after NCPE assessment | 18 |

Each year's patients are the average of uptake at the start and the end of the year, so a market that opens
part-way through a year (England in July 2027, Ireland in July 2028) contributes from that year.

## Costs (£)

| Input | Value | Note |
|---|---:|---|
| Pre-launch investment (2026) | 2,500,000 | Dossiers, advisory boards, launch readiness |
| Launch marketing, years 1-3 | 1,800,000 / 1,000,000 / 400,000 | On top of ongoing marketing |
| Field force (allocated share, a year) | 900,000 | Shared neurology team; stops at loss of exclusivity |
| Medical affairs (a year) | 450,000 | |
| Ongoing marketing | 8% of revenue | |
| Cost of goods | 8% of revenue | |
| Discount rate | 8% | Hurdle rate for NPV |

All product, price and cost figures are invented for a fictional product. Epidemiology figures come from the
public sources named and should be checked before any real use.

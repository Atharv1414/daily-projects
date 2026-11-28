# Interview notes: Launch Forecast & Business Case

## 30-second version

"I built a patient-based launch forecast and business case for a new add-on epilepsy therapy across the UK
and Ireland. It starts from about 650,000 people with epilepsy and narrows them down to around 70,000
addressable patients. Then it models when each market opens (NICE in England, SMC in Scotland, HSE in
Ireland), how quickly uptake grows, and what happens to price at loss of exclusivity. The base case is
worth about £10 million, and it's positive in 94% of Monte Carlo runs. But the tornado showed that peak share
drives almost everything, so I recommended making it the launch KPI, with a 3.5% break-even line to track
against."

## STAR

- **Situation:** Leadership needs to decide whether to launch, and how much to invest.
- **Task:** Forecast patients and revenue by market, turn that into a P&L and NPV, and show how certain the
  answer is.
- **Action:** Built an epidemiology funnel from public sources; modelled access timing per nation and an
  S-curve to peak; used the 70% price fall I'd measured for lacosamide in NHS data as the loss-of-exclusivity
  assumption; built low/base/high scenarios, a tornado, a 5,000-run Monte Carlo and a break-even calculation;
  built the same model in Excel with live formulas and a scenario switch, and tested that Excel and Python
  agree.
- **Result:** A clear recommendation (proceed, with peak share as the KPI and early market-access work), a
  risk register with stage gates, and a model finance can audit cell by cell.

## Questions you may be asked

**What is a patient-based forecast?** Start from the number of patients, not from sales history: how many
people have the condition, how many are eligible, how many you can win and how quickly, then multiply by
price and persistence. It's the standard approach for a launch, because there's no sales history yet.

**Why does access timing matter so much?** In the UK and Ireland a medicine is barely used until it's
reimbursed: NICE in England, SMC in Scotland, and the HSE in Ireland after an NCPE assessment. Each month of
delay is a month of lost revenue that is never made up within the patent life. In the model, a 12-month
delay everywhere halves the NPV.

**What's the biggest risk?** Peak share. Moving it from 3.5% to 9% swings the NPV from about zero to over
£20 million. That's why I calculated the break-even share (3.5%) and recommended tracking share of new
add-on starts against it from year 2.

**Why a Monte Carlo as well as scenarios?** Scenarios move everything together, which is useful for a story
but unrealistic. Monte Carlo varies the six uncertain inputs independently and gives a probability: positive
NPV in 94% of runs, with P10 to P90 of £1.1m to £17.0m.

**How did you check the forecast is realistic?** Against real data. Cenobamate, a newer add-on, cost the NHS
about £11 million in English primary care in the year to June 2025. Our base peak for the whole UK and
Ireland is £8.1 million, so the base case isn't aggressive.

**Did you find any mistakes in your own model?** Yes. My first version measured each year at its midpoint,
which gave England zero revenue in the launch year even though it opens in July. I changed it to average
uptake over the year. A test now checks that markets contribute from the year they open.

## Skills this shows (match to the job description)

- Data interpretation and analytics: epidemiology, forecasting, sensitivity and simulation.
- Contributing to data-driven decisions: NPV, break-even, recommendation with conditions, stage gates.
- Preparing reports: business case, Excel model with a scenario switch, risk register.
- Commercial understanding: market access (NICE, SMC, HSE), loss of exclusivity, net price, persistence.

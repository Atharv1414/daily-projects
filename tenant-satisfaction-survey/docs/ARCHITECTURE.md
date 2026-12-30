# Architecture

## Data flow

```mermaid
flowchart TB
    subgraph Made up
        W[World: register, 85,644 repairs, invitations, answers] --> E[Export with planted faults]
        W --> T[(Truth)]
    end
    E --> L[load: clean, log, one answer per home and year]
    L --> K[rake: weights to match the register]
    L --> F[fit: multilevel logistic model]
    F --> PS[poststratify: every home, as if phoned]
    K & PS --> CH[Change and its parts]
    PS --> PL[Neighbourhoods] & DR[Repairs]
    T -. "charts and tests only" .-> CH
```

The analysis reads four CSV files and nothing else. The truth sits in a separate file that only one chart and the tests open.

## The model

`satisfied ~ year + online + age + repairs + tenure + home type + has email + place + place by year`

* Places, and how each place changed, are drawn towards zero by spreads the data decides (EM around Newton steps).
* Intervals come from 2,000 to 4,000 draws from the normal approximation at the best fit.
* To answer the main question, every home on the register is predicted for both years with `online` set to zero, and the two totals are compared draw by draw.

## Decisions

| Decision | Instead of | Why |
|---|---|---|
| Use the random split to measure the effect of the form | Compare phone and online over the whole year | After June only people without an email address were phoned. They are older and more satisfied, which exaggerates the gap (−17.3 against −14.2). |
| Adjust online answers to the phone | Adjust to online | Last year was all by phone. It is a choice of yardstick, not a claim that the phone is right. |
| Keep the whole mode difference as one number | Split it into "harsher answers" and "different people reply" | The trial cannot tell the two apart, and the headline needs only the sum. |
| Write the model in NumPy | Install a Bayesian package | About 100 lines, 0.2 s a fit, and so 400 repeats are practical. A test checks that the slope at the answer is zero. |
| Rake on six margins, capped at 5 | Cell weights | Cells by 18 places and five ages would often be empty. |
| Rank by draws | Rank the averages | A list of averages hides that ranks 2 to 11 are often interchangeable. |
| Count repairs in the six months to 30 September | Up to each person's survey date | The same definition works for homes that never answered, which is needed to predict them. |
| Fail when a group has no responses | Skip it | Weights would quietly stop matching the register. |

## What the tests check

Planted faults are found one for one. The cleaned answers equal what was "really" said. Sample sizes match the regulator's table. The parts add up to the reported change. The truth is inside the adjusted interval and outside the raw one. Six other worlds behave the same way.

## Limitations

* The made-up tenants follow the same kind of model that is fitted to them. The study shows that the arithmetic and the use of the trial are right. It does not show that real tenants behave this way.
* The form is assumed to lower answers equally for everyone, on the log-odds scale. The trial by age hints at nothing else, but it is too small to rule it out.
* The gap seen from April to June is assumed to last all year.
* People who answer neither calls nor forms are assumed to be like similar people who do.
* The repairs result is an association. Clearing repairs would be better tested with a phased start.

## Next steps

Model all five answers and not just satisfied or not, let the effect of the form vary by age with shrinkage, and add the other eleven tenant questions.

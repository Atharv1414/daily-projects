# Architecture

```mermaid
flowchart TB
    raw[Raw export<br/>duplicates, misspelled codes,<br/>stuck timers, missing customers] --> clean[Clean contacts + log]
    clean --> hazard[Chance of another contact<br/>by days since the last] --> window[Repeat window]
    window --> problems[Contacts grouped into problems]
    clean --> problems
    problems --> causes[Causes: problems, repeats, minutes]
    problems --> pilot[Pilot effect and interval]
    clean --> profile[Calls by month, weekday, half hour]
    profile --> curve[Posts needed at any workload]
    causes & pilot & curve --> options[Options appraisal]
    options --> docs[Business case, backlog, charts]
    truth[(Planted truth)] -. scores .-> problems
```

One pass through `pipeline.run` builds everything. The report only formats results, so a number in the document can't differ from the number in the model.

## Decisions

### 1. The repeat window is estimated

Contact centres usually count a repeat within 7 or 30 days. Here the chance of another contact is worked out for each day since the last one, among customers still being followed. It starts high and settles at a background rate. While it is above twice the background, more than half of that day's contacts are there because of the last one. That gives 17 days.

| Window | Real repeats among those found | Real repeats found |
|---:|---:|---:|
| 7 days | 87% | 65% |
| 14 days | 83% | 81% |
| **17 days (chosen)** | **81%** | **82%** |
| 30 days | 74% | 84% |

The truth wasn't used to choose it. I first ended the window where the chance was close to the background, which gave 29 days and let in too many coincidences.

### 2. A vague code joins the problem before it

A quarter of repeats are logged as "general" or "complaint". They take the cause of the problem they follow, if it's recent. If a problem starts with a vague code, the first informative one names it. Contacts with a different kind of topic start a new problem, even a day later.

*Rejected:* matching on the exact code. Advisers often choose a neighbouring one ("estimated" for "too high"), so links would be missed.

### 3. Teams are the unit in the pilot

There are 80,000 contacts but only 24 teams, and only 6 of them in the pilot. Contacts handled by one team share its habits. So the comparison is between team averages, on a log scale, with an interval that allows the two groups to vary differently. First contacts too close to the end of the year are left out of both groups, because they haven't had time to come back.

### 4. Erlang A, not Erlang C

The older formula assumes nobody hangs up. When a centre is busy that predicts endless queues and too many staff. Erlang A includes patience. The integrals are done numerically, and results are compared with a simulation of 60,000 calls, and with Erlang C when patience is made very long.

*Rejected:* simulating the whole year. It gives the same answer thousands of times more slowly, and noise would hide small differences between options.

### 5. Workload is one number in the simulations

A full staffing calculation covers 1,200 combinations of month, weekday and half hour. Ten thousand simulations of four options over five years need 200,000 of them. So posts are tabulated at 19 workloads and looked up. Fewer calls and shorter calls aren't quite the same to a queue. A test checks that the difference is under 0.6 of a post across the range the options cover.

### 6. Every option meets the same weather

In each simulated world, the pilot effect, cost overruns, and share of savings taken are drawn once and used for all the options. B and D share the same draws for the fixes they have in common. Otherwise two nearly identical options would appear to beat each other at random.

### 7. The pilot's gain can fade, and its cost doesn't

The simulations let up to half of the drop in repeats disappear at scale, and keep the longer handling time. That is a pessimistic pairing, and it decides between B and D. It is stated in the business case, and a longer trial is recommended to replace it with evidence.

### 8. Documents are generated

The business case, backlog and charts are written from the results. The prose around the numbers was written for this result, so if the assumptions change a lot, the words need reading again.

## Known limitations

- **The effects of the fixes are judgements,** not measurements. Break-even is reported for that reason.
- **All causes share one average handling time in the queue model.** Removing long calls helps slightly more than removing short ones, beyond the minutes themselves.
- **No callbacks or outbound calls,** and callers who hang up don't ring back.
- **Weekday hours only,** as the invented centre is closed at weekends.
- **Ombudsman costs** assume a fixed share of long-running problems escalates.

## Next steps

Measure the refund fix as it rolls out and replace its assumed effect, then the same for each fix in turn.

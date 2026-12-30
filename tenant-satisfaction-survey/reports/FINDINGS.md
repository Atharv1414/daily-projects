# Findings

*Calderwick Homes is a made-up landlord with 14,800 homes. Written by `tenant-survey analyse`.*

## The answer

Reported satisfaction fell from **71.1%** to **63.0%**: -8.1 points (-10.5 to -5.6). About **6 of those points come from moving the survey from phone to online**. The change in how tenants feel is best put at **-1.9 points (-4.7 to +1.0)**. That range includes no change at all, though a small fall is the likelier reading (89% chance). A fall of more than three points has a 23% chance.

![Change by method](1_headline.png)

![Steps from last year to this year](2_where_the_fall_came_from.png)

## Why we can tell

In April to June 2025, tenants with an email address were split at random between a call and a form. The two groups were alike, so any gap is due to the method. The form came out **-14.2 points (-18.6 to -9.9)** against the phone. Part of that is people answering a form more harshly, and part is that unhappy people are keener to fill one in. The trial measures both together. About half of this year's responses came by form, so the headline moved by less than the full gap.

Weighting alone does not find this. It makes the people who answered look like all tenants (age, tenure, home, neighbourhood, email, repairs), but it cannot see that the same person answers a form differently. After weighting, the fall is still -7.8 points (-10.4 to -5.2). And simply comparing phone with online outside the trial gives -17.3 points, which is too much, because only people with no email address were being phoned by then.

![Trial result by age](3_random_trial.png)

![Response rates](4_who_answers.png)

## Where to look

The simple table puts Bankfoot, Fellgate and Dyehouse at the bottom. The data supports naming only **Bankfoot** with confidence. Fellgate, Dyehouse, Hollin Bank and Eastmoor could each be in the bottom three, and nobody can say which from this survey.

![Neighbourhoods](5_neighbourhoods.png)

![Chance of being in the bottom three](6_chance_of_bottom_three.png)

## What would help

Tenants whose repairs were on time are as satisfied as those who needed none. Late ones are not. If the pattern is cause and effect:

* no repair left open past its target: **+2.1 points** overall (+1.8 to +2.4), from 895 homes;
* no repair finished late: **+2.6 points** (+2.1 to +3.2), from 2,443 homes.

Per home put right, clearing the open ones does **2.2 times** as much. Start there.

![Satisfaction by repair history](7_repairs.png)

## Recommendations

1. **Do not report this as a collapse, and do not change contractor because of it.** Publish the reported figure, explain the change of method as the regulator requires, and show the adjusted figure beside it.
2. **Clear repairs that are open past their target first**, starting with Bankfoot.
3. **Keep a small random split every year** (about 500 calls and 500 forms), so that next year's figure can be compared with this one.
4. **Stop publishing a ranked list.** Publish intervals, or groups.

## Is the sample big enough?

For 14,800 homes the regulator asks for a margin of 3 points. That needs 916 responses with these weights (design effect 1.04). There were 4,589, which gives 1.2 points. **The sample was large enough. It was the method that changed.** A bigger sample of forms would only have been more certain of the wrong comparison.

## Cautions

* The adjustment turns forms into calls. It does not say which is the honest answer. People may be polite on the phone, or franker on a form.
* It assumes the phone-to-form gap seen in April to June held for the rest of the year.
* The repairs result is an association, with age, home, neighbourhood and method held fixed.
* The headline is one landlord's data with one random draw. The made-up worlds below have the same shape as the model, so real life would be harder.

## Does the method work in general?

The whole exercise was repeated in 400 made-up worlds, half with no change and half with a fall of about 5 points.

| Method | Average error | 95% interval holds the truth | Says 'fall' when nothing changed | Says 'fall' when there was one |
|---|---|---|---|---|
| As reported | -6.7 points | 0% | 100% | 100% |
| Weighted only | -6.7 points | 0% | 100% | 100% |
| Weighted, and as if by phone | 0.0 points | 97% | 4% | 93% |

![Errors across worlds](8_repeated_worlds.png)

The league table is a more modest story. The model's typical error for a neighbourhood is 2.5 points against 2.7 for the simple average, and it finds 2.25 of the three worst places against 2.21. **It is hardly better at naming them.** Its value is that it says how unsure it is: its intervals hold the truth 96% of the time.

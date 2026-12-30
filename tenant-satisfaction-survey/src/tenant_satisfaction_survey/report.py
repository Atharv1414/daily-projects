"""Writes the findings. Every number comes from the run, so words and data cannot disagree."""

from __future__ import annotations

import pandas as pd

from .change import ChangeResult
from .clean import Cleaned
from .places import shortlist
from .planning import margin, required_margin, required_responses
from .study import summarise
from .weights import Estimate
from .world import YEARS


def points(e: Estimate) -> str:
    return f"{100 * e.value:+.1f} points ({100 * e.low:+.1f} to {100 * e.high:+.1f})"


def share(e: Estimate) -> str:
    return f"{100 * e.value:.1f}%"


def names(places: list[str]) -> str:
    if len(places) < 2:
        return places[0] if places else "no neighbourhood"
    return ", ".join(places[:-1]) + " and " + places[-1]


def markdown(frame: pd.DataFrame) -> str:
    head = [frame.index.name or "", *frame.columns]
    lines = ["| " + " | ".join(map(str, head)) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(map(str, row)) + " |" for row in frame.itertuples()]
    return "\n".join(lines)


def findings(
    data: Cleaned,
    result: ChangeResult,
    table: pd.DataFrame,
    lift: pd.DataFrame,
    runs: pd.DataFrame | None,
) -> str:
    homes = len(data.homes) // 2
    before, after = YEARS
    n = result.raw[after].responses
    effect = result.design_effects[after]
    need = required_responses(homes, result.adjusted[after].value, effect)
    achieved = margin(n / effect, homes, result.adjusted[after].value)
    picks = shortlist(table)
    open_, late = lift.iloc[0], lift.iloc[1]
    asked = 100 * result.steps["points"].iloc[1]
    text = f"""# Findings

*Calderwick Homes is a made-up landlord with {homes:,} homes. Written by `tenant-survey analyse`.*

## The answer

Reported satisfaction fell from **{share(result.raw[before])}** to **{share(result.raw[after])}**: \
{points(result.raw_change)}. About **{abs(asked):.0f} of those points come from moving the survey \
from phone to online**. The change in how tenants feel is best put at \
**{points(result.adjusted_change)}**. That range includes no change at all, though a small fall is \
the likelier reading ({100 * result.chance_real_fall:.0f}% chance). A fall of more than three points \
has a {100 * result.chance_fall_over_three_points:.0f}% chance.

![Change by method](1_headline.png)

![Steps from last year to this year](2_where_the_fall_came_from.png)

## Why we can tell

In April to June 2025, tenants with an email address were split at random between a call and a form. \
The two groups were alike, so any gap is due to the method. The form came out \
**{points(result.trial)}** against the phone. Part of that is people answering a form more harshly, and \
part is that unhappy people are keener to fill one in. The trial measures both together. About half of \
this year's responses came by form, so the headline moved by less than the full gap.

Weighting alone does not find this. It makes the people who answered look like all tenants \
(age, tenure, home, neighbourhood, email, repairs), but it cannot see that the same person answers a \
form differently. After weighting, the fall is still {points(result.weighted_change)}. And simply \
comparing phone with online outside the trial gives {100 * result.outside_trial_gap:+.1f} points, \
which is too much, because only people with no email address were being phoned by then.

![Trial result by age](3_random_trial.png)

![Response rates](4_who_answers.png)

## Where to look

The simple table puts {names(picks["simple"])} at the bottom. The data supports naming only \
**{names(picks["named"])}** with confidence. {names(picks["possible"])} could each be in the bottom \
three, and nobody can say which from this survey.

![Neighbourhoods](5_neighbourhoods.png)

![Chance of being in the bottom three](6_chance_of_bottom_three.png)

## What would help

Tenants whose repairs were on time are as satisfied as those who needed none. Late ones are not. If \
the pattern is cause and effect:

* no repair left open past its target: **{100 * open_.gain:+.1f} points** overall \
({100 * open_.low:+.1f} to {100 * open_.high:+.1f}), from {int(open_.homes):,} homes;
* no repair finished late: **{100 * late.gain:+.1f} points** ({100 * late.low:+.1f} to \
{100 * late.high:+.1f}), from {int(late.homes):,} homes.

Per home put right, clearing the open ones does \
**{open_.gain_per_1000_homes / late.gain_per_1000_homes:.1f} times** as much. Start there.

![Satisfaction by repair history](7_repairs.png)

## Recommendations

1. **Do not report this as a collapse, and do not change contractor because of it.** Publish the \
reported figure, explain the change of method as the regulator requires, and show the adjusted \
figure beside it.
2. **Clear repairs that are open past their target first**, starting with {names(picks["named"])}.
3. **Keep a small random split every year** (about 500 calls and 500 forms), so that next year's \
figure can be compared with this one.
4. **Stop publishing a ranked list.** Publish intervals, or groups.

## Is the sample big enough?

For {homes:,} homes the regulator asks for a margin of {100 * required_margin(homes):.0f} points. \
That needs {need:,} responses with these weights (design effect {effect:.2f}). There were {n:,}, \
which gives {100 * achieved:.1f} points. **The sample was large enough. It was the method that \
changed.** A bigger sample of forms would only have been more certain of the wrong comparison.

## Cautions

* The adjustment turns forms into calls. It does not say which is the honest answer. People may be \
polite on the phone, or franker on a form.
* It assumes the phone-to-form gap seen in April to June held for the rest of the year.
* The repairs result is an association, with age, home, neighbourhood and method held fixed.
* The headline is one landlord's data with one random draw. The made-up worlds below have the same \
shape as the model, so real life would be harder.
"""
    if runs is not None:
        summary = summarise(runs)
        shown = pd.DataFrame(
            {
                "Average error": summary["average error (points)"].map(
                    lambda x: f"{x:+.1f} points".replace("-0.0", "0.0")
                ),
                "95% interval holds the truth": summary["interval holds the truth"].map(_percent),
                "Says 'fall' when nothing changed": summary["false alarms"].map(_percent),
                "Says 'fall' when there was one": summary["real falls caught"].map(_percent),
            }
        )
        shown.index = pd.Index(
            ["As reported", "Weighted only", "Weighted, and as if by phone"], name="Method"
        )
        text += f"""
## Does the method work in general?

The whole exercise was repeated in {len(runs)} made-up worlds, half with no change and half with a \
fall of about {-100 * runs.loc[runs["world"] == "fall", "truth"].mean():.0f} points.

{markdown(shown)}

![Errors across worlds](8_repeated_worlds.png)

The league table is a more modest story. The model's typical error for a neighbourhood is \
{100 * runs["modelled_error"].mean():.1f} points against {100 * runs["simple_error"].mean():.1f} for \
the simple average, and it finds {runs["modelled_hits"].mean():.2f} of the three worst places \
against {runs["simple_hits"].mean():.2f}. **It is hardly better at naming them.** Its value is that \
it says how unsure it is: its intervals hold the truth {_percent(runs["inside_interval"].mean())} of \
the time.
"""
    return text


def _percent(value: float) -> str:
    return f"{100 * value:.0f}%"

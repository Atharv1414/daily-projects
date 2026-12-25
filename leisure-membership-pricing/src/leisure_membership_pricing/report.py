"""Write docs/RECOMMENDATIONS.md from the results. Formatting only: no number is computed here
that the tests cannot also see in ``Results``."""

from __future__ import annotations

from . import config as c
from .pipeline import Results
from .scenarios import option_prices


def money(x: float) -> str:
    sign = "-" if x < 0 else ""
    x = abs(x)
    return f"{sign}£{x / 1e6:.2f}m" if x >= 999_500 else f"{sign}£{x / 1e3:.0f}k"


def pct(x: float, signed: bool = True) -> str:
    return f"{x:+.0%}" if signed else f"{x:.0%}"


def tick(ok: bool) -> str:
    return "✅" if ok else "❌"


def options_table(r: Results) -> str:
    lines = [
        "| Option | Extra income (12 mo) | Members in a year | Busiest gym hour | Concession members "
        "| Closes gap | Crowding OK | Concessions OK |",
        "|---|---:|---:|---:|---:|:-:|:-:|:-:|",
    ]
    for a in r.appraisals:
        p = a.projection
        lines.append(
            f"| **{p.option.code}.** {p.option.name} | {money(a.extra_income)} | {p.members_end:,.0f} "
            f"| {p.peak_utilisation:.1%} ({p.busiest_centre}) | {pct(a.concession_change)} "
            f"| {tick(a.closes_gap)} | {tick(a.peak_ok)} | {tick(a.concessions_ok)} |"
        )
    return "\n".join(lines)


def summary_lines(r: Results) -> list[str]:
    """The headline numbers, shared by the CLI and the report."""
    p = r.pilot
    hold = r.appraisals[0].projection
    worst = r.peaks_today.iloc[0]
    rec = r.recommended
    out = [
        f"{r.log.rows_in:,} CRM rows in, {r.log.rows_out:,} spells after cleaning, "
        f"{hold.members_end:,.0f} members projected a year from now if prices are held",
        "",
        "Standard price pilot (£36 -> £39 at 3 of 6 centres, July 2025)",
        f"  churn: {pct(p.churn_ratio.point - 1)} (95% CI {pct(p.churn_ratio.low - 1)} to "
        f"{pct(p.churn_ratio.high - 1)}); a before-and-after alone says {pct(r.naive_ratio - 1)}",
        f"  placebo test on a fake start date: {pct(p.placebo_churn_ratio.point - 1)} "
        f"(CI {pct(p.placebo_churn_ratio.low - 1)} to {pct(p.placebo_churn_ratio.high - 1)})",
        f"  joiners: {pct(p.join_ratio.point - 1)} (CI {pct(p.join_ratio.low - 1)} to "
        f"{pct(p.join_ratio.high - 1)}); moves to Off-Peak: +{p.extra_downgrade.point:.2%} of "
        "Standard members a month",
        f"  price elasticity of churn {p.churn_elasticity.point:.1f}, of joiners "
        f"{p.join_elasticity.point:.1f}",
        "",
        f"Busiest gym: {worst['centre']} at {worst['peak_utilisation']:.0%} of capacity at "
        f"{worst['busiest_hour']:02d}:00 on weekdays (limit {c.MAX_PEAK_UTILISATION:.0%})",
        "",
        f"{'option':40} {'extra income':>12} {'peak':>6} {'concessions':>12}  verdict",
    ]
    for a in r.appraisals:
        o = a.projection.option
        verdict = "meets all" if a.passes else "fails " + ", ".join(a.fails)
        out.append(
            f"{o.code + '. ' + o.name:40} {money(a.extra_income):>12} "
            f"{a.projection.peak_utilisation:>6.1%} {pct(a.concession_change):>12}  {verdict}"
        )
    out.append("")
    if rec:
        out.append(
            f"Recommended: {rec.projection.option.code}. {rec.projection.option.name}. It still earns "
            f"more than holding prices unless the price elasticity of churn reaches {r.break_even:.1f} "
            f"(the pilot estimate is {p.churn_elasticity.point:.1f})."
        )
    else:
        f = r.focus
        out.append(
            f"No option meets every criterion, so none is recommended. {f.projection.option.code} comes "
            f"closest: it fails {' and '.join(f.fails)}."
        )
    return out


def _headline(r: Results) -> str:
    """The recommendation, or a plain statement that there isn't one."""
    f, hold = r.focus, r.appraisals[0]
    o = f.projection.option
    worst = r.peaks_today.iloc[0]
    facts = f"""- It brings in **{money(f.extra_income)}** more membership income over 12 months than holding
  prices, against a funding gap of {money(c.FUNDING_GAP)}.
- It takes {worst["centre"]}'s busiest weekday hour from **{worst["peak_utilisation"]:.1%}** of capacity
  today to **{f.projection.peak_utilisation:.1%}** in the same month next year, against a limit of
  {c.MAX_PEAK_UTILISATION:.0%}.
- Concession members change by **{pct(f.concession_change)}** against holding prices.
- It ends the year with about **{f.projection.members_end:,.0f}** members,
  {hold.projection.members_end - f.projection.members_end:,.0f} fewer than if prices were held. Fewer members
  paying more is the trade-off, and the board should agree it knowingly."""
    if r.recommended:
        n = sum(a.passes for a in r.appraisals)
        why = "the only option that meets" if n == 1 else f"the highest-income of {n} options that meet"
        return f"""**Adopt option {o.code}: {o.name}.** {o.description} It is {why} all three criteria
agreed before the analysis.

{facts}"""
    return f"""**None of the {len(r.appraisals)} options meets all three criteria agreed before the analysis, so this
paper does not recommend one.**

Option {o.code} ({o.name}) comes closest. It fails on {" and ".join(f.fails)}:

{facts}

Before prices change, the board needs either a further option that meets every criterion, or an open
decision to relax one. A near miss should not be passed off as a pass."""


def _option_notes(r: Results) -> str:
    out = []
    for a in r.appraisals:
        p = a.projection
        verdict = "meets all three criteria" if a.passes else "fails on " + " and ".join(a.fails)
        out.append(
            f"- **{p.option.code}** {verdict}: {money(a.extra_income)} extra, busiest hour "
            f"{p.peak_utilisation:.1%}, concession members {a.concession_change:+.1%}. {p.option.description}"
        )
    return "\n".join(out)


def _stress_table(r: Results) -> str:
    lines = [
        "| Assumption, at each end of its range | Extra income | Busiest gym hour | Fails |",
        "|---|---:|---:|---|",
    ]
    for x in r.stress.itertuples():
        lines.append(f"| {x.assumption} | {money(x.extra_income)} | {x.peak:.1%} | {x.fails or 'none'} |")
    return "\n".join(lines)


def build(r: Results) -> str:
    p = r.pilot
    f = r.focus
    o = f.projection.option
    worst = r.peaks_today.iloc[0]
    t = r.tornado.set_index("assumption")
    worst_case = float(r.tornado["low"].min())
    widest = str(r.tornado.iloc[-1]["assumption"])
    held = int((r.stress["fails"] == "").sum())
    max_rise = max(
        new / r.base.prices[k] - 1
        for a in r.appraisals
        for k, new in option_prices(a.projection.option, r.base.prices).items()
    )
    log_rows = "\n".join(f"| {rule} | {n:,} |" for rule, n in r.log.steps)
    joiner_note = (
        "The joiner effect is uncertain (its interval includes zero)."
        if p.join_ratio.covers(1.0)
        else "The joiner effect is clear of zero."
    )
    placebo_note = (
        f"""- **The method passes a placebo test.** Run on a fake start date before the pilot, it finds
  {pct(p.placebo_churn_ratio.point - 1)}, with an interval that includes zero. There is no sign that the two
  groups of centres were moving apart before the price changed."""
        if p.placebo_churn_ratio.covers(1.0)
        else f"""- **The method fails its placebo test.** On a fake start date it finds
  {pct(p.placebo_churn_ratio.point - 1)}, so treat the pilot result with caution."""
    )
    income_note = (
        "so the finding that raising prices beats holding them survives each test"
        if worst_case > 0
        else "so raising prices could lose money"
    )
    next_steps = (
        """board decision → 30 days' notice to members (contract terms) → new prices from the next
billing month → three-month review against the tracker."""
        if r.recommended
        else """model a further option aimed at the criterion that is missed, or ask the board to
revisit that criterion openly → board decision → 30 days' notice to members → three-month review."""
    )

    return f"""# Membership Pricing Review: Recommendations

*{c.TRUST} · for the Chief Executive, Finance Director and Head of Operations · generated by
`pricing-review build` from data to {c.LAST_MONTH}. The trust, its centres and all data are invented.*

## Recommendation

{_headline(r)}

## 1. The question

Membership income has to rise by {money(c.FUNDING_GAP)} over the next 12 months to cover the
energy and pay increases in the budget. The Head of Operations is worried that the July 2025 price
pilot drove members away, and the evening peak at Stanbury Cross is generating complaints. The
review answers three questions:

1. What did the pilot price rise actually do to churn, joiners and tier choice?
2. How crowded is each gym, and when?
3. Which pricing option closes the gap without an overcrowded gym or fewer members on concessions?

Requirements, stakeholders and acceptance criteria are in [BRD.md](BRD.md).

## 2. The data

The CRM export has one row per membership spell. Each rule is applied in code and logged:

| Rule | Rows |
|---|---:|
| Rows in the export | {r.log.rows_in:,} |
{log_rows}
| **Spells used** | **{r.log.rows_out:,}** |

Turnstile swipes for {c.SWIPE_MONTH} give visits by centre, tier and hour. They are compared with
gym capacities from the fire certificates.

## 3. What the pilot did

![Standard churn at pilot and other centres](charts/pilot.png)

| Measure | Pilot effect | 95% interval |
|---|---:|---:|
| Monthly Standard churn | {pct(p.churn_ratio.point - 1)} | {pct(p.churn_ratio.low - 1)} to {pct(p.churn_ratio.high - 1)} |
| Standard joiners | {pct(p.join_ratio.point - 1)} | {pct(p.join_ratio.low - 1)} to {pct(p.join_ratio.high - 1)} |
| Standard to Off-Peak moves a month | +{p.extra_downgrade.point:.2%} of members | +{p.extra_downgrade.low:.2%} to +{p.extra_downgrade.high:.2%} |
| *Placebo: a fake pilot in Oct 2024* | {pct(p.placebo_churn_ratio.point - 1)} | {pct(p.placebo_churn_ratio.low - 1)} to {pct(p.placebo_churn_ratio.high - 1)} |

- **Churn did rise, by about {p.churn_ratio.point - 1:.0%}, not {r.naive_ratio - 1:.0%}.** A simple before
  and after at the pilot centres says {pct(r.naive_ratio - 1)}. Most of that gap is the budget gym that
  opened in September 2025, which raised churn at every centre. The three centres that kept £36
  show it, and the difference in differences removes it.
{placebo_note}
- **As elasticities:** each 1% on the price raises churn by {p.churn_elasticity.point:.1f}% and
  {"lowers" if p.join_elasticity.point < 0 else "raises"} joiners by {abs(p.join_elasticity.point):.1f}%. {joiner_note}
- **Some members trade down instead of leaving.** That keeps income and, because Off-Peak members
  cannot use the gym from 16:00 to 20:00, it also relieves the peak.

## 4. Where the gyms are full

![Weekday gym use by centre](charts/peaks.png)

{worst["centre"]} reaches **{worst["peak_utilisation"]:.0%}** of capacity at {worst["busiest_hour"]:02d}:00
and is above 90% for {worst["hours_over"]} weekday hours. No other gym goes above
{r.peaks_today["peak_utilisation"].iloc[1]:.0%}. These are averages over the month, so single evenings will be busier or quieter.

## 5. The options

{options_table(r)}

![Extra income by option](charts/options.png)

{_option_notes(r)}

![Stanbury Cross before and after](charts/stanbury.png)

## 6. How sure we are

![Sensitivity of option {o.code}](charts/tornado.png)

Each row moves one assumption and tests option {o.code} against all three criteria again:

{_stress_table(r)}

- **Option {o.code} meets every criterion in {held} of these {len(r.stress)} cases.** Income and crowding pull in opposite
  directions: if members barely react to price the gap closes but the gym stays full, and if they react
  strongly the gym empties but the income falls short.
- **The biggest risk to income is: {widest.lower()}.** It moves the extra income between
  {money(float(t.loc[widest, "low"]))} and {money(float(t.loc[widest, "high"]))}.
- **It earns less than holding prices only if the price elasticity of churn reaches {r.break_even:.1f}** (the pilot
  estimate is {p.churn_elasticity.point:.1f}, upper bound {p.churn_elasticity.high:.1f}).
- **The worst single case is {money(worst_case)} against holding prices,** {income_note}.
- **Two assumptions go beyond the pilot.** It only changed Standard, and only by {p.price_change:.1%}. The largest rise
  in these options is {max_rise:.1%}, so its effect is an extrapolation.

## 7. Risks and next steps

| Risk | Mitigation | Owner |
|---|---|---|
| Churn reacts more than the pilot suggests | Monthly churn tracker by centre and tier against the projection; review at month 3 with a pre-agreed trigger (churn more than 15% above projection for two months) | Head of Membership |
| Members see a local price as unfair (option E) | Explain it as the price of peak access, and promote Off-Peak at £{c.BASE_PRICES["off_peak"] * 1.05:.0f} and other centres | Marketing Lead |
| Premium members trade down to Standard (not modelled) | Track Premium to Standard moves; it lowers income but not crowding | Finance Business Partner |
| Concession members squeezed by other costs | Concession frozen; report numbers to the board quarterly | Chief Executive |

**Next steps:** {next_steps}

## Assumptions

- Projection from each centre's own last 12 months of churn, joiners and tier changes, without seasonality.
- Tiers the pilot did not test respond like Standard (stress-tested at half and double).
- The response to price is linear over the range of the options (up to +{max_rise:.0%}; the pilot tested +{p.price_change:.0%}).
- Members are everyone live at any point in the month, today and in the projection. Month 12 is the same
  calendar month as the turnstile data.
- Average gym visit lasts an hour, so visits in an hour ≈ people on the floor.
- Income is membership fees only (no pay-as-you-go, swimming lessons or catering).
"""

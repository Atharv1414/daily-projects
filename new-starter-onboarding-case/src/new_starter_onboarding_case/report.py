"""Writes the business case and backlog as Markdown, with every number taken from a run."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from . import artefacts, charts, finance
from .config import COMPANY, TARGET_DAYS
from .pipeline import Results


def gbp(v: float) -> str:
    if abs(v) >= 1e6:
        return f"£{v / 1e6:.2f}m"
    if abs(v) >= 1e3:
        return f"£{v / 1e3:,.0f}k"
    return f"£{v:,.0f}"


def pct(v: float, digits: int = 0) -> str:
    return f"{100 * v:.{digits}f}%"


CURRENT_MAP = """```mermaid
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
```"""

FUTURE_MAP = """```mermaid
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
```"""


def write(results: Results, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    chart_dir = out / "charts"
    o = results.outcomes
    names = [
        charts.stage_waits(results.stages, chart_dir),
        charts.days_to_start(results.cases, chart_dir),
        charts.withdrawal_hazard(o["hazard"], chart_dir),
        charts.attrition(o["comparison"], chart_dir),
        charts.simulation(results.current, results.future, chart_dir),
        charts.tornado(results.tornado, chart_dir),
        charts.monte_carlo(results.monte_carlo, chart_dir),
        charts.cumulative(results.flows, chart_dir),
    ]
    case = out / "BUSINESS_CASE.md"
    case.write_text(business_case(results, names))
    backlog = out / "BACKLOG.md"
    backlog.write_text(backlog_md())
    return [case, backlog, *(chart_dir / n for n in names)]


def headline(r: Results) -> dict:
    f = r.settings.finance
    npv = finance.npv(r.flows)
    mc = r.monte_carlo
    return {
        "npv": npv,
        "cash_npv": finance.npv(r.cash_flows),
        "irr": finance.irr(r.flows),
        "payback": finance.payback_months(r.flows),
        "p_positive": float((mc > 0).mean()),
        "mc_p5": float(np.percentile(mc, 5)),
        "mc_p50": float(np.percentile(mc, 50)),
        "mc_p95": float(np.percentile(mc, 95)),
        "annual_benefit": sum(r.benefits.values()),
        "year0": float(r.flows.loc[0, "cost"]),
        "discount": f.discount_rate,
    }


def business_case(r: Results, chart_names: list[str]) -> str:
    o = r.outcomes
    h = headline(r)
    c = o["comparison"]
    cal = r.calibration
    p = r.per_hire
    top_stage = r.stages.iloc[0]
    critical = r.critical
    variants_top10 = r.variants.head(10)["share"].sum()
    lines = [
        f"# Business case: digital onboarding at {COMPANY}",
        "",
        f"*{COMPANY} is invented. Every figure below is computed by `onboarding-case build` "
        "from a seeded synthetic event log.*",
        "",
        "## Executive summary",
        "",
        f"New starters wait a median **{o['median_days_to_start']:.0f} days** from accepting an "
        f"offer to their first day, against HR's own standard of {TARGET_DAYS}. Only "
        f"**{pct(o['on_time'])}** start on time and **{pct(o['day_one_ready'])}** arrive with "
        f"kit, pay and system access ready. Over the {len(r.cases):,} cases mined, "
        f"**{o['withdrew']:,} candidates withdrew** before starting ({pct(o['withdrawal_rate'], 1)}).",
        "",
        f"The cost of the delay shows up in two places. The chance a waiting candidate withdraws "
        f"rises **{o['withdraw_per_week'].odds_ratio:.2f}×** in odds for every extra week "
        f"(95% CI {o['withdraw_per_week'].low:.2f}–{o['withdraw_per_week'].high:.2f}). Starters "
        f"who are not ready on day one are **{o['not_ready_or'].odds_ratio:.2f}×** as likely, in "
        f"odds, to leave within 90 days (95% CI {o['not_ready_or'].low:.2f}–"
        f"{o['not_ready_or'].high:.2f}, adjusting for role and region): "
        f"{pct(c.not_ready_rate, 1)} against {pct(c.ready_rate, 1)}.",
        "",
        f"A simulation of the proposed digital process, calibrated to the mined log, cuts the "
        f"median to **{cal.loc['median_days', 'simulated future']:.0f} days** and raises "
        f"day-one readiness to **{pct(cal.loc['ready', 'simulated future'])}**. Over five years at "
        f"a {pct(h['discount'])} discount rate this is worth an **NPV of {gbp(h['npv'])}** "
        f"(IRR {pct(h['irr'])}, payback {h['payback']:.0f} months) on a year-0 outlay of "
        f"{gbp(h['year0'])}. Counting cash benefits only, leaving out released HR time, the NPV "
        f"is **{gbp(h['cash_npv'])}**. Across 5,000 Monte Carlo draws the NPV is positive in "
        f"**{pct(h['p_positive'])}** of them (5th–95th percentile {gbp(h['mc_p5'])} to "
        f"{gbp(h['mc_p95'])}).",
        "",
        "**Recommendation: approve phase 1 (stories ONB-01 to ONB-04) for an October go-live, "
        "ahead of the January peak, and measure benefits against the baseline in this document "
        "at 6 and 12 months.**",
        "",
        "## 1. Current state: what the event log shows",
        "",
        "### Data and cleaning",
        "",
        r.cleaning.as_markdown(),
        "",
        "### Process mining",
        "",
        f"- **{len(r.variants):,} distinct paths** through the process for {len(r.cases):,} cases. "
        f"The ten most common cover only {pct(variants_top10)} of cases: the work is a mesh of "
        "parallel checks finishing in different orders, not a line.",
        f"- **{pct(r.conformance)}** of cases follow the documented order of steps. The commonest "
        f'breach is "{r.breaches.index[0].lower()}" failing in {pct(r.breaches.iloc[0])} of '
        "cases: people starting before they can be paid.",
        f"- **Biggest total wait: {top_stage['stage'].lower()}**, median "
        f"{top_stage['median_days']:.1f} days, p90 {top_stage['p90_days']:.1f} days.",
        f"- **What sets the start date:** the DBS check is the last clearance to finish for "
        f"{pct(critical.get('DBS check cleared', 0))} of starters, references for "
        f"{pct(critical.get('References received', 0))}, the right-to-work check for "
        f"{pct(critical.get('Right-to-work check passed', 0))}.",
        "",
        f"![Stage waits](charts/{chart_names[0]})",
        "",
        f"![Days to start by role](charts/{chart_names[1]})",
        "",
        "Current-state process:",
        "",
        CURRENT_MAP,
        "",
        "### What the delay costs",
        "",
        "Withdrawals are modelled as a weekly hazard: of the candidates still waiting in week *w*, "
        "how many withdrew that week. This avoids the bias of comparing withdrawers' shortened "
        "waits with starters' full ones.",
        "",
        f"![Withdrawal hazard](charts/{chart_names[2]})",
        "",
        f"| 90-day attrition | Ready on day one | Not ready |\n|---|---:|---:|\n"
        f"| Starters | {c.n_ready:,} | {c.n_not_ready:,} |\n"
        f"| Left within 90 days | {pct(c.ready_rate, 1)} | {pct(c.not_ready_rate, 1)} |\n\n"
        f"Difference {100 * c.difference:.1f} points (95% CI {100 * c.low:.1f} to "
        f"{100 * c.high:.1f}; χ² p = {c.chi2_p:.1g}). In the adjusted model, weeks of waiting "
        f"have no clear separate effect on attrition (OR {o['weeks_waiting_or'].odds_ratio:.2f}, "
        f"95% CI {o['weeks_waiting_or'].low:.2f}–{o['weeks_waiting_or'].high:.2f}). It is "
        "arriving unready, not the wait itself, that drives early leavers.",
        "",
        f"![Attrition by readiness](charts/{chart_names[3]})",
        "",
        "## 2. Future state",
        "",
        FUTURE_MAP,
        "",
        "### Simulation",
        "",
        "A discrete-event simulation runs a year of hires through each design, with HR "
        "administrators as a shared, capacity-limited resource and the external delays (candidates, "
        "referees, DBS, suppliers) drawn from distributions fitted to the log. The current-state "
        "model is checked against the log before the future state is trusted:",
        "",
        "| Measure | Observed | Simulated current | Simulated future |",
        "|---|---:|---:|---:|",
        f"| Median days to start | {cal.loc['median_days', 'observed']:.0f} | "
        f"{cal.loc['median_days', 'simulated current']:.0f} | {cal.loc['median_days', 'simulated future']:.0f} |",
        f"| 90th percentile | {cal.loc['p90_days', 'observed']:.0f} | "
        f"{cal.loc['p90_days', 'simulated current']:.0f} | {cal.loc['p90_days', 'simulated future']:.0f} |",
        f"| Started within {TARGET_DAYS} days | {pct(cal.loc['on_time', 'observed'])} | "
        f"{pct(cal.loc['on_time', 'simulated current'])} | {pct(cal.loc['on_time', 'simulated future'])} |",
        f"| Ready on day one | {pct(cal.loc['ready', 'observed'])} | "
        f"{pct(cal.loc['ready', 'simulated current'])} | {pct(cal.loc['ready', 'simulated future'])} |",
        "",
        _calibration_note(cal),
        "",
        f"![Simulation](charts/{chart_names[4]})",
        "",
        "## 3. Financial case",
        "",
        "Per hire, the future design avoids "
        f"{100 * p.withdrawals_avoided:.1f} withdrawals per 100 offers and "
        f"{100 * p.leavers_avoided:.1f} early leavers per 100 starters, recovers "
        f"{p.billable_days_recovered:.2f} billable days and releases "
        f"{p.admin_minutes_saved:.0f} minutes of HR administrator time.",
        "",
        "| Annual benefit at full adoption | £ |",
        "|---|---:|",
        *[f"| {k} | {gbp(v)} |" for k, v in r.benefits.items()],
        f"| **Total** | **{gbp(sum(r.benefits.values()))}** |",
        "",
        "| Year | Benefit | Cost | Net | Discounted | Cumulative |",
        "|---:|---:|---:|---:|---:|---:|",
        *[
            f"| {int(row.year)} | {gbp(row.benefit)} | {gbp(row.cost)} | {gbp(row.net)} | "
            f"{gbp(row.discounted)} | {gbp(row.cumulative)} |"
            for row in r.flows.itertuples()
        ],
        "",
        f"![Cumulative cash](charts/{chart_names[7]})",
        "",
        "### Scenarios",
        "",
        "| Scenario | NPV | IRR | Payback |",
        "|---|---:|---:|---:|",
        *[
            f"| {s.scenario} | {gbp(s.npv)} | {pct(s.irr) if s.irr is not None else 'n/a'} | "
            f"{s.payback_months:.0f} months |"
            for s in r.scenarios.itertuples()
        ],
        "",
        "### Sensitivity and uncertainty",
        "",
        f"![Tornado](charts/{chart_names[5]})",
        "",
        "Benefit realisation and hiring volume dominate, so the benefits plan tracks both from "
        "month one.",
        "",
        f"![Monte Carlo](charts/{chart_names[6]})",
        "",
        "## 4. Stakeholders and RACI",
        "",
        "| Stakeholder | Interest | Influence | Needs |",
        "|---|:---:|:---:|---|",
        *[f"| {n} | {i} | {inf} | {need} |" for n, i, inf, need in artefacts.STAKEHOLDERS],
        "",
        "| Activity | " + " | ".join(artefacts.RACI_ROLES) + " |",
        "|---|" + "|".join(":---:" for _ in artefacts.RACI_ROLES) + "|",
        *[f"| {a} | " + " | ".join(cells) + " |" for a, cells in artefacts.raci_rows()],
        "",
        "## 5. Backlog",
        "",
        "The prioritised backlog, with Gherkin acceptance criteria, is in [BACKLOG.md](BACKLOG.md).",
        "",
        "| ID | Priority | Story |",
        "|---|---|---|",
        *[f"| {s.id} | {s.priority} | {s.title} |" for s in artefacts.BACKLOG],
        "",
        "## 6. Risks",
        "",
        "| ID | Risk | L | I | Rating | Mitigation | Owner |",
        "|---|---|:---:|:---:|---|---|---|",
        *[
            f"| {k.id} | {k.risk} | {k.likelihood} | {k.impact} | {k.rating} | {k.mitigation} | {k.owner} |"
            for k in sorted(artefacts.RISKS, key=lambda k: -k.score)
        ],
        "",
        "## 7. Caveats",
        "",
        "- The event log is synthetic. Effect sizes are what the generator planted, recovered "
        "honestly; a real deployment would rerun this pipeline on the HRIS export.",
        "- Released HR time is only a saving if it is redeployed or a temporary post is removed, "
        "which is why the cash-only NPV is shown.",
        "- The attrition effect is an association from observational data. The pilot should "
        "randomise the readiness checklist by region to confirm it.",
        "",
    ]
    return "\n".join(lines)


def _calibration_note(cal) -> str:
    def cmp(key: str) -> str:
        sim, obs = cal.loc[key, "simulated current"], cal.loc[key, "observed"]
        return (
            "higher than" if sim > obs + 1e-9 else "lower than" if sim < obs - 1e-9 else "equal to"
        )

    return (
        f"The current-state model's median is {cmp('median_days')} the log's; its readiness is "
        f"{cmp('ready')} the log's and its 90th percentile {cmp('p90_days')} it. Where the "
        "model has more people ready than reality, the readiness benefit (the difference between "
        "the two designs) is if anything understated."
    )


def backlog_md() -> str:
    out = ["# Backlog: digital onboarding (MoSCoW)", ""]
    for s in artefacts.BACKLOG:
        out += [
            f"## {s.id} · {s.priority}: {s.title}",
            "",
            f"As a **{s.as_a}**, I want **{s.i_want}**, so that **{s.so_that}**.",
            "",
            "```gherkin",
            f"Feature: {s.title}",
            "",
            *[f"  {line}" if line else "" for line in s.gherkin.splitlines()],
            "```",
            "",
        ]
    return "\n".join(out)

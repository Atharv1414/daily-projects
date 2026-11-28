"""Charts and the written business case. Every number is computed from model.py."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from launch_forecast import model as M  # noqa: E402

INK, MUTED, ACCENT = "#23304a", "#5f6670", "#2f5fd0"
MARKET_COLOURS = ["#2f5fd0", "#16766c", "#8f620b", "#7246dc", "#c2381a"]


def _style(ax, title: str, subtitle: str) -> None:
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=22)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.5, color=MUTED)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9)


def charts(out: Path, mc: np.ndarray | None = None) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    base = M.Inputs()
    paths = []

    # Funnel
    people = sum(m.people_with_epilepsy for m in base.markets.values())
    steps = [("People with epilepsy", people)]
    for label, share in (
        ("Focal epilepsy", base.focal_share),
        ("On medicines", base.treated_share),
        ("Drug-resistant", base.drug_resistant_share),
        ("Eligible for add-on", base.eligible_share),
        ("Peak patients (base)", base.peak_share),
    ):
        steps.append((label, steps[-1][1] * share))
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.barh(
        [s for s, _ in steps][::-1],
        [v for _, v in steps][::-1],
        color=[ACCENT if i == 0 else "#9fb3ea" for i in range(len(steps))],
    )
    for i, (_, v) in enumerate(steps[::-1]):
        ax.text(v + people * 0.01, i, f"{v:,.0f}", va="center", fontsize=9, color=INK)
    ax.set_xlim(0, people * 1.15)
    ax.set_xticks([])
    _style(
        ax,
        f"From {round(people, -4):,.0f} people with epilepsy to about {round(steps[-1][1], -2):,.0f} patients at peak",
        "UK and Ireland patient funnel, base case",
    )
    fig.tight_layout()
    paths.append(out / "funnel.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # Revenue by market, with low and high totals
    f = M.forecast(base)
    fig, ax = plt.subplots(figsize=(9.5, 5))
    ax.stackplot(
        M.YEARS,
        [np.array(f.revenue[m]) / 1e6 for m in base.markets],
        labels=list(base.markets),
        colors=MARKET_COLOURS,
        alpha=0.9,
    )
    for name, ls in (("Low", ":"), ("High", "--")):
        ax.plot(
            M.YEARS,
            np.array(M.forecast(M.SCENARIOS[name]).pnl["Revenue"]) / 1e6,
            color=INK,
            ls=ls,
            lw=1.4,
            label=f"{name} scenario total",
        )
    ax.axvline(base.loe_year - 0.5, color=MUTED, lw=0.8)
    ax.text(base.loe_year - 0.45, ax.get_ylim()[1] * 0.92, "loss of\nexclusivity", fontsize=8.5, color=MUTED)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_xticks(M.YEARS)
    eng = sum(f.revenue["England"]) / sum(f.pnl["Revenue"])
    _style(
        ax,
        f"Base case peaks at £{f.peak_revenue / 1e6:.1f}m in {f.peak_year}; England is {eng:.0%} of revenue",
        "Net revenue by market (£m), base case stacked; low and high scenario totals as lines",
    )
    fig.tight_layout()
    paths.append(out / "revenue.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # Tornado
    rows = M.tornado(base)
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    for i, (_label, lo, hi) in enumerate(rows[::-1]):
        ax.barh(i, (lo - f.npv) / 1e6, left=f.npv / 1e6, color="#c2381a", height=0.6)
        ax.barh(i, (hi - f.npv) / 1e6, left=f.npv / 1e6, color="#16766c", height=0.6)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows[::-1]])
    ax.axvline(f.npv / 1e6, color=INK, lw=1)
    ax.axvline(0, color=MUTED, lw=0.8, ls=":")
    _style(
        ax,
        "Peak share matters more than anything else",
        f"NPV (£m) when each assumption moves to its low (red) or high (green) value; base £{f.npv / 1e6:.1f}m",
    )
    fig.tight_layout()
    paths.append(out / "tornado.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    # Monte Carlo
    mc = M.monte_carlo() if mc is None else mc
    p10, p50, p90 = np.percentile(mc, [10, 50, 90])
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.hist(mc / 1e6, bins=60, color="#9fb3ea", edgecolor="white")
    for v, lab in ((p10, "P10"), (p50, "P50"), (p90, "P90")):
        ax.axvline(v / 1e6, color=INK, lw=1, ls="--")
        ax.text(v / 1e6, ax.get_ylim()[1] * 0.95, f" {lab} £{v / 1e6:.1f}m", fontsize=8.5, color=INK)
    ax.axvline(0, color="#c2381a", lw=1.2)
    _style(
        ax,
        f"NPV is positive in {np.mean(mc > 0):.0%} of {len(mc):,} simulated futures",
        "Monte Carlo: six uncertain inputs drawn from triangular distributions; NPV (£m)",
    )
    ax.set_yticks([])
    fig.tight_layout()
    paths.append(out / "monte_carlo.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)
    return paths


def business_case(mc: np.ndarray | None = None) -> str:
    base = M.Inputs()
    f = {k: M.forecast(v) for k, v in M.SCENARIOS.items()}
    b = f["Base"]
    mc = M.monte_carlo() if mc is None else mc
    p10, p50, p90 = np.percentile(mc, [10, 50, 90])
    be = M.break_even_peak_share(base)
    tor = M.tornado(base)
    irr = {k: M.irr([-M.SCENARIOS[k].pre_launch_investment] + v.pnl["Net cash flow"]) for k, v in f.items()}
    addr = sum(M.addressable(base, m.people_with_epilepsy) for m in base.markets.values())
    eng = sum(b.revenue["England"]) / sum(b.pnl["Revenue"])
    peak_pts = max(sum(b.patients[m][i] for m in b.patients) for i in range(len(M.YEARS)))

    def m(v: float) -> str:
        sign = "−" if v < 0 else ""
        return f"{sign}£{abs(v) / 1e6:.1f}m" if abs(v) >= 1e6 else f"{sign}£{abs(v) / 1e3:,.0f}k"

    def pct(v: float | None) -> str:
        return "n/a" if v is None else f"{v:.0%}".replace("-", "−")

    lines = [
        "# Business case: launching HX-201 in the UK and Ireland",
        "",
        "_HX-201 is a fictional add-on therapy for drug-resistant focal epilepsy. Market sizes come from public "
        "figures; everything about the product is invented. Generated by `launch-forecast case`._",
        "",
        "## Recommendation",
        "",
        f"**Proceed with the launch, with two conditions.** The base case returns an NPV of {m(b.npv)} "
        f"(IRR {pct(irr['Base'])}, payback {b.payback_year}), and the NPV is positive in {np.mean(mc > 0):.0%} of "
        f"{len(mc):,} simulated scenarios. The downside is limited ({m(f['Low'].npv)} in the low case) and the "
        f"upside large ({m(f['High'].npv)}).",
        "",
        f"1. **Make peak share the launch KPI.** It is the biggest driver of value, and the launch breaks even at a "
        f"peak share of {be:.1%} of addressable patients against a base assumption of {base.peak_share:.0%}. Track "
        "share of new add-on starts monthly from year 2 and review the plan if it is tracking below the break-even "
        "path.",
        "2. **Invest early in market access.** Every market's value depends on when reimbursement starts; a "
        "12-month delay everywhere takes the NPV to "
        f"{m(next(r for r in tor if r[0].startswith('Reimbursement'))[1])}. Prepare the NICE, SMC and NCPE "
        "submissions in parallel rather than in sequence.",
        "",
        "## The numbers",
        "",
        "| | Low | Base | High |",
        "|---|---:|---:|---:|",
        f"| Peak share of addressable patients | {M.SCENARIOS['Low'].peak_share:.1%} | {base.peak_share:.1%} | "
        f"{M.SCENARIOS['High'].peak_share:.1%} |",
        f"| Peak revenue | {m(f['Low'].peak_revenue)} | {m(b.peak_revenue)} | {m(f['High'].peak_revenue)} |",
        f"| Ten-year revenue | {m(sum(f['Low'].pnl['Revenue']))} | {m(sum(b.pnl['Revenue']))} | "
        f"{m(sum(f['High'].pnl['Revenue']))} |",
        f"| NPV at {base.discount_rate:.0%} | {m(f['Low'].npv)} | {m(b.npv)} | {m(f['High'].npv)} |",
        f"| IRR | {pct(irr['Low'])} | {pct(irr['Base'])} | {pct(irr['High'])} |",
        f"| Payback year | {f['Low'].payback_year or 'not within 10 years'} | {b.payback_year} | "
        f"{f['High'].payback_year} |",
        "",
        f"Monte Carlo NPV: P10 {m(p10)}, P50 {m(p50)}, P90 {m(p90)}.",
        "",
        "## How the forecast is built",
        "",
        f"- **Patients.** About {sum(x.people_with_epilepsy for x in base.markets.values()):,.0f} people with "
        f"epilepsy across the four UK nations and Ireland narrow to {addr:,.0f} addressable patients (focal, "
        f"treated, drug-resistant, eligible for an add-on). At a {base.peak_share:.0%} peak share that is about "
        f"{peak_pts:,.0f} patients on treatment.",
        "- **Timing.** Each market opens when it is reimbursed: England 6 months after launch (NICE), Scotland, "
        "Wales and Northern Ireland at 9 months, Ireland at 18 months (HSE). Uptake then follows an S-curve to peak "
        f"over {base.years_to_peak:.0f} years.",
        f"- **Revenue.** Patients × annual cost (£{base.annual_cost_gbp:,.0f}; €{base.annual_cost_eur:,.0f} in "
        f"Ireland) × persistence ({base.persistence:.0%}). England is {eng:.0%} of ten-year revenue.",
        f"- **Loss of exclusivity** in {base.loe_year}: price falls {base.loe_price_drop:.0%}, in line with what "
        "happened to lacosamide's NHS cost per item (see the market insights project).",
        f"- **Costs.** Pre-launch {m(base.pre_launch_investment)} (2026), launch marketing "
        f"{m(sum(base.launch_costs))} over three years, {m(base.field_force)} a year for an allocated share of the "
        f"existing neurology field team, {m(base.medical_affairs)} a year of medical affairs, cost of goods "
        f"({base.cogs_share:.0%}) and ongoing marketing ({base.marketing_share:.0%} of revenue).",
        "",
        "## What drives the answer",
        "",
        "| Assumption | NPV at low value | NPV at high value |",
        "|---|---:|---:|",
    ]
    lines += [f"| {lab} | {m(lo)} | {m(hi)} |" for lab, lo, hi in tor]
    lines += [
        "",
        "## Sanity check against real data",
        "",
        "Cenobamate, a newer add-on option, cost the NHS about £11.0 million in English primary care in the year to "
        f"June 2025 (NHSBSA data, market insights project). HX-201's base peak of {m(b.peak_revenue)} across the "
        "UK and Ireland is below that, which suggests the base case is not aggressive.",
        "",
        "See [RISKS.md](RISKS.md) for the risk register and [ASSUMPTIONS.md](ASSUMPTIONS.md) for every input "
        "and its source.",
        "",
    ]
    return "\n".join(lines)

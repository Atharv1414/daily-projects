"""Data-quality checks on the reduced RTT tables. `rtt-recovery build` stops if any fails.

Published reference points (NHS England statistical press notices) check that the reduction reproduces the official
figures. The official England totals add estimates for trusts that did not report, so the list size is compared
with a tolerance, and the 18-week share (which those estimates barely move) more tightly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rtt_recovery import data as D
from rtt_recovery.model import months_between

# Published England figures, including NHS England's estimates for non-reporting trusts.
PUBLISHED = {
    "2026-03": {"pct_18": 0.653, "source": "NHS England RTT statistics, March 2026 (65% interim target met)"},
    "2026-07": {"pct_18": 0.653, "waiting": 7.33e6, "source": "NHS England RTT statistics, July 2026"},
}


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


def checks() -> list[Check]:
    pm = D.provider_month()
    n = D.national()
    ms = D.months()
    out: list[Check] = []

    expected = [ms[0], *months_between(ms[0], ms[-1])]
    out.append(Check("Every month present", ms == expected, f"{len(ms)} months, {ms[0]} to {ms[-1]}, no gaps"))

    neg = int((pm[D.FLOW_COLS] < 0).sum().sum())
    out.append(Check("No negative counts", neg == 0, f"{neg} negative values"))

    bad = int((pm["under_18"] > pm["waiting"]).sum() + (pm["over_52"] > pm["waiting"] - pm["under_18"]).sum())
    out.append(Check("Wait bands inside the list", bad == 0, f"{bad} rows where under-18 or over-52 exceed the list"))

    tot = pm[pm["specialty"] == D.TOTAL].groupby(["month", "provider"])["waiting"].sum()
    parts = pm[pm["specialty"] != D.TOTAL].groupby(["month", "provider"])["waiting"].sum()
    diff = int((tot - parts.reindex(tot.index, fill_value=0)).abs().max())
    out.append(Check("Specialties add up to the total", diff == 0, f"largest difference {diff} pathways"))

    b = D.national_bins()
    binsum = b[b["specialty"] == D.TOTAL].groupby("month")["pathways"].sum()
    gap = float((binsum - n["waiting"]).abs().max())
    out.append(Check("Week-by-week counts match the list", gap == 0, f"largest difference {gap:.0f}"))

    count = pm[pm["specialty"] == D.TOTAL].groupby("month")["provider"].nunique()
    swing = float(count.pct_change().abs().max())
    out.append(
        Check(
            "Number of reporting providers stable",
            swing < 0.10,
            f"{count.min()}-{count.max()} providers a month; largest month-to-month change {swing:.1%}",
        )
    )

    move = float(n["waiting"].pct_change().abs().max())
    out.append(Check("No jump in the list size", move < 0.05, f"largest month-to-month change {move:.1%}"))

    rem = n["other_removals"].dropna()
    out.append(
        Check("Other removals are positive", bool((rem > 0).all()), f"{rem.min():,.0f} to {rem.max():,.0f} a month")
    )

    names = D.specialties()
    missing = sorted(set(pm["specialty"]) - set(names))
    out.append(Check("Every specialty has a name", not missing, f"missing: {missing or 'none'}"))

    unknown = sorted(set(pm["provider"]) - set(D.providers()["provider"]))
    out.append(Check("Every provider has a name and ICB", not unknown, f"missing: {unknown[:5] or 'none'}"))

    for month, ref in PUBLISHED.items():
        ours = float(n.loc[month, "pct_18"])
        out.append(
            Check(
                f"18-week share matches NHS England ({month})",
                abs(ours - ref["pct_18"]) <= 0.002,
                f"ours {ours:.2%}, published {ref['pct_18']:.1%} ({ref['source']})",
            )
        )
        if "waiting" in ref:
            share = float(n.loc[month, "waiting"] / ref["waiting"])
            out.append(
                Check(
                    f"List size within estimates for missing trusts ({month})",
                    0.95 <= share <= 1.0,
                    f"reported providers {n.loc[month, 'waiting'] / 1e6:.2f}m = {share:.1%} of the "
                    f"published {ref['waiting'] / 1e6:.2f}m",
                )
            )

    stats = np.isfinite(n["pct_18"]).all()
    out.append(Check("18-week share defined every month", bool(stats), "no empty months"))
    return out


def report_md(cs: list[Check] | None = None) -> str:
    cs = cs or checks()
    lines = [
        "# Data quality",
        "",
        f"{sum(c.passed for c in cs)} of {len(cs)} checks pass. `rtt-recovery build` stops if any fails.",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    lines += [f"| {c.name} | {'Pass' if c.passed else '**Fail**'} | {c.detail} |" for c in cs]
    return "\n".join(lines) + "\n"

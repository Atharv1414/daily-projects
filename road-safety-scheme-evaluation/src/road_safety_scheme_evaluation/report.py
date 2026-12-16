"""Runs the whole analysis and writes the findings. Every number in the text comes from the run."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from . import charts
from .clean import Clean, load
from .config import Money
from .economics import collision_value, value_for_money
from .evaluate import ALL, all_methods, placebo, site_table, untreated_model
from .model import SafetyModel
from .screening import compare_rankings, rank_sites
from .severity import RecordingStep, ksi_change, recording_step, shares

PLACEBO_YEAR = 2019
PLACEBO_SITES = 60
NEXT_SITES = 20


@dataclass
class Analysis:
    data: Clean
    model: SafetyModel
    results: pd.DataFrame
    placebo: pd.DataFrame
    placebo_years: pd.DataFrame
    step: RecordingStep
    ksi: dict[str, float]
    collision_value: float
    money: pd.DataFrame
    ranked: pd.DataFrame
    rankings: pd.DataFrame

    def effect(self, method: str, scheme: str = ALL) -> pd.Series:
        rows = self.results
        return rows[(rows["scheme"] == scheme) & (rows["method"] == method)].iloc[0]

    def value(self, method: str, scheme: str) -> pd.Series:
        rows = self.money
        return rows[(rows["scheme"] == scheme) & (rows["method"] == method)].iloc[0]


def analyse(folder: Path, money: Money | None = None) -> Analysis:
    money = money or Money()
    data = load(folder)
    model = untreated_model(data.panel)
    results = all_methods(data.panel, model)
    fake, yearly = placebo(data.panel, PLACEBO_YEAR, PLACEBO_SITES)
    step = recording_step(data.panel)
    worth = collision_value(data.collisions, money)
    sites = site_table(data.panel, model)
    ranked = rank_sites(data.panel)
    return Analysis(
        data,
        model,
        results,
        fake,
        yearly,
        step,
        ksi_change(data.panel, step),
        worth,
        value_for_money(results, data.schemes, sites, worth, money),
        ranked,
        compare_rankings(ranked, PLACEBO_SITES),
    )


def pct(ratio: float) -> str:
    return f"{abs(ratio - 1):.0%} {'fewer' if ratio < 1 else 'more'}"


def span(row: pd.Series) -> str:
    """The 95% interval, as a range of change, smallest fall first."""
    return f"{row['high'] - 1:+.0%} to {row['low'] - 1:+.0%}"


def scheme_rows(a: Analysis) -> list[str]:
    order = a.results[(a.results["method"] == "empirical_bayes") & (a.results["scheme"] != ALL)]
    lines = []
    for scheme in order.sort_values("ratio")["scheme"]:
        naive, bayes = a.effect("before_after", scheme), a.effect("empirical_bayes", scheme)
        worth = a.value("empirical_bayes", scheme)
        back = f"£{worth['bcr']:.1f} (£{worth['bcr_low']:.1f} to £{worth['bcr_high']:.1f})"
        lines.append(
            f"| {scheme} | {int(bayes['sites'])} | {naive['ratio'] - 1:+.0%} "
            f"| {bayes['ratio'] - 1:+.0%} | {span(bayes)} | {back.replace('£-', '-£')} |"
        )
    return lines


def findings(a: Analysis) -> str:
    naive, trend, bayes = (a.effect(m) for m in ("before_after", "comparison", "empirical_bayes"))
    fake = a.placebo.set_index("method")
    rank = a.rankings.set_index("score")
    capital = a.data.schemes["capital_cost"].sum()
    lines = [
        "# Findings",
        "",
        "Written by the report command. Every number comes from the run.",
        "",
        "## Did the schemes work?",
        "",
        f"Yes, but by much less than a before-and-after count suggests. The council spent "
        f"£{capital / 1e6:.1f}m on {int(bayes['sites'])} sites. Collisions there afterwards were "
        f"{pct(naive['ratio'])} than in the three years before. Allowing for the county's trend, "
        f"{pct(trend['ratio'])}. Allowing also for how the sites were chosen, "
        f"**{pct(bayes['ratio'])}** (95% interval {span(bayes)}).",
        "",
        "## Why the simple count misleads",
        "",
        f"The council picked the sites with the worst three-year records. Do the same with sites "
        f"that got nothing, and the worst {PLACEBO_SITES} go on to have "
        f"{pct(fake.loc['before_after', 'ratio'])} collisions, or "
        f"{pct(fake.loc['comparison', 'ratio'])} after allowing for the "
        f"trend. The empirical Bayes estimate for them is "
        f"{fake.loc['empirical_bayes', 'ratio'] - 1:+.0%} ({span(fake.loc['empirical_bayes'])}), "
        "which includes no effect, as it should.",
        "",
        "## By type of scheme",
        "",
        "| Scheme | Sites | Before and after | Empirical Bayes | 95% interval "
        "| Back for each £1 (95% interval) |",
        "|---|---:|---:|---:|---:|---:|",
        *scheme_rows(a),
        "",
        f"Preventing one collision is valued at £{a.collision_value:,.0f}, from the recent mix of "
        "severities. Costs and benefits cover ten years at a 3.5% discount rate.",
        "",
        "## Serious injuries",
        "",
        f"From 2021 the share of collisions recorded as fatal or serious jumped from "
        f"{a.step.share_before:.1%} to {a.step.share_after:.1%} at sites with no scheme. The forms "
        f"changed, not the roads. On paper, fatal and serious collisions at treated sites changed "
        f"by {a.ksi['recorded_change']:+.0%}. On one consistent basis it was "
        f"{a.ksi['adjusted_change']:+.0%}. Neither figure allows for how the sites were chosen.",
        "",
        "## Where to build next",
        "",
        f"The {PLACEBO_SITES} untreated sites with the worst 2020 to 2022 record would be expected "
        f"to have {rank.loc['recent', 'top_expected']:.0f} collisions in the next three years if "
        f"the record carried on. They had {rank.loc['recent', 'top_later']:.0f}. The empirical "
        f"Bayes list was forecast to have {rank.loc['bayes', 'top_expected']:.0f} and had "
        f"{rank.loc['bayes', 'top_later']:.0f}. The two lists catch almost the same number of "
        "collisions. What improves is the forecast that goes into the business case.",
        "",
        "## What we did to the data",
        "",
        "| Table | Step | Rows |",
        "|---|---|---:|",
        *[f"| {r.table} | {r.step} | {r.rows:,} |" for r in a.data.log.frame().itertuples()],
        "",
    ]
    return "\n".join(lines)


def write(a: Analysis, reports: Path, docs: Path) -> None:
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "findings.md").write_text(findings(a))
    a.results.round(4).to_csv(reports / "effects.csv", index=False)
    a.money.round(3).to_csv(reports / "value_for_money.csv", index=False)
    following = a.ranked.sort_values("excess", ascending=False).head(NEXT_SITES)
    following.drop(columns="later").round(2).to_csv(reports / "next_sites.csv")
    summary = {
        "alpha": a.model.alpha,
        "coefficients": a.model.coefficients(),
        "collision_value": a.collision_value,
        "recording_step": {k: float(v) for k, v in asdict(a.step).items()},
        "ksi": a.ksi,
        "placebo": a.placebo.set_index("method")["ratio"].to_dict(),
        "rankings": a.rankings.set_index("score").to_dict("index"),
    }
    (reports / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    charts.headline(a.results, a.placebo, docs / "headline.png")
    charts.placebo_years(a.placebo_years, PLACEBO_YEAR, docs / "placebo_years.png")
    charts.scheme_types(a.results, docs / "scheme_types.png")
    charts.value(a.money, docs / "value.png")
    charts.severity(shares(a.data.panel), a.step, docs / "severity.png")
    charts.what_next(a.ranked, docs / "what_next.png")

"""Charts, metrics and a plain-language report."""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from retention_uplift.evaluation import qini_curve
from retention_uplift.pipeline import Study

INK, MUTED, GRID = "#1f2933", "#6b7785", "#e3e7ec"
UPLIFT, RISK, GREY = "#0b6e99", "#c8553d", "#9aa5b1"


def _axes(title: str, subtitle: str, size: tuple[float, float] = (8, 4.8)):
    fig, ax = plt.subplots(figsize=size, dpi=130, layout="constrained")
    ax.set_title(f"{title}\n", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.text(0, 1.03, subtitle, transform=ax.transAxes, color=MUTED, fontsize=9.5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, folder: Path, name: str) -> None:
    fig.savefig(folder / name)
    plt.close(fig)


def chart_qini(study: Study, folder: Path) -> None:
    fig, ax = _axes(
        "Both rankings beat random calling by a wide margin",
        "Extra customers kept per 1,000 in the base, test set",
    )
    for name, colour, label in (
        (study.chosen, UPLIFT, "Ranked by predicted uplift"),
        ("churn_risk", RISK, "Ranked by churn risk"),
    ):
        curve = qini_curve(study.scores[name], study.test.t, study.test.y)
        ax.plot(curve.share * 100, curve.kept, color=colour, linewidth=2.2, label=label)
    ax.plot([0, 100], [0, curve.kept[-1]], color=GREY, linestyle="--", label="Random order")
    ax.set_xlabel("Share of customers offered the discount (%)", color=MUTED)
    ax.legend(frameon=False, labelcolor=INK, loc="lower right")
    _save(fig, folder, "qini.png")


def chart_profit(study: Study, folder: Path) -> None:
    fig, ax = _axes(
        "The offer only pays for a small group",
        "Estimated extra profit per 1,000 customers by share offered, £, test set",
    )
    data = study.profit_by_share[study.profit_by_share["share"] <= 0.6]
    ax.axhline(0, color=MUTED, linewidth=1)
    ax.plot(data["share"] * 100, data["uplift"], color=UPLIFT, linewidth=2.2)
    ax.plot(data["share"] * 100, data["churn_risk"], color=RISK, linewidth=2.2)
    last = data.iloc[-1]
    for column, colour, label in (
        ("uplift", UPLIFT, "by uplift"),
        ("churn_risk", RISK, "by churn risk"),
    ):
        ax.annotate(
            label,
            (last["share"] * 100, last[column]),
            xytext=(6, 0),
            textcoords="offset points",
            color=colour,
            fontsize=10,
            va="center",
            annotation_clip=False,
        )
    ax.set_xlabel("Share of customers offered the discount (%)", color=MUTED)
    ax.yaxis.set_major_formatter(lambda v, _: f"{'-' if v < 0 else ''}£{abs(v):,.0f}")
    _save(fig, folder, "profit_by_share.png")


def chart_bands(study: Study, folder: Path) -> None:
    inside = study.bands["predicted"].between(study.bands["low"], study.bands["high"]).sum()
    fig, ax = _axes(
        f"The prediction sits inside the measured range in {inside} bands of {len(study.bands)}",
        "Change in the chance of staying, points. Bars are 95% intervals, test set",
    )
    b = study.bands
    measured = b["measured"] * 100
    ax.errorbar(
        b["band"],
        measured,
        yerr=[measured - b["low"] * 100, b["high"] * 100 - measured],
        fmt="o",
        color=UPLIFT,
        capsize=3,
        label="Measured in the pilot",
    )
    ax.plot(b["band"], b["predicted"] * 100, color=RISK, marker="_", markersize=16, linewidth=0,
            markeredgewidth=2.5, label="Predicted")  # fmt: skip
    ax.axhline(0, color=MUTED, linewidth=1)
    ax.set_xticks(b["band"])
    ax.set_xlabel("Tenth of customers, highest predicted uplift first", color=MUTED)
    ax.legend(frameon=False, labelcolor=INK)
    _save(fig, folder, "uplift_by_band.png")


def chart_risk_against_uplift(study: Study, folder: Path) -> None:
    fig, ax = _axes(
        "Likely to leave is not the same as likely to be kept",
        "Each dot is a test customer. Coloured dots are worth an offer",
        (8, 5.2),
    )
    rng = np.random.default_rng(0)
    rows = rng.choice(len(study.gain), min(6_000, len(study.gain)), replace=False)
    risk = (1 - study.model.stay_without(study.test.x))[rows] * 100
    uplift = study.scores[study.chosen][rows] * 100
    worth = study.gain[rows] > 0
    ax.scatter(risk[~worth], uplift[~worth], s=6, color=GREY, alpha=0.45, linewidth=0)
    ax.scatter(risk[worth], uplift[worth], s=8, color=UPLIFT, alpha=0.8, linewidth=0)
    ax.axhline(0, color=MUTED, linewidth=1)
    ax.set_xlabel("Predicted chance of leaving if left alone (%)", color=MUTED)
    ax.set_ylabel("Predicted effect of the offer (points)", color=MUTED)
    _save(fig, folder, "risk_against_uplift.png")


def chart_observational(study: Study, folder: Path) -> None:
    fig, ax = _axes(
        "The old call log gets the answer backwards",
        "Estimated effect of the offer on staying, points, with 95% intervals",
        (8, 3.4),
    )
    data = study.observational.iloc[::-1].reset_index(drop=True)
    colours = [UPLIFT, GREY, RISK]
    for i, row in data.iterrows():
        ax.plot([row["low"], row["high"]], [i, i], color=colours[i], linewidth=3)
        ax.plot(row["estimate"], i, "o", color=colours[i], markersize=8)
    ax.axvline(0, color=MUTED, linewidth=1)
    ax.axvline(data["true_effect"].iloc[0], color=INK, linestyle=":", linewidth=1.5)
    ax.text(data["true_effect"].iloc[0], 2.42, " true effect", color=INK, fontsize=9)
    ax.set_yticks(range(3), data["source"])
    ax.set_ylim(-0.5, 2.7)
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", labelsize=10, labelcolor=INK)
    _save(fig, folder, "observational_bias.png")


def chart_learning(study: Study, folder: Path) -> None:
    fig, ax = _axes(
        "A small pilot would have hidden the opportunity",
        "True profit per 1,000 customers from the chosen model, £, by customers used to train it",
    )
    data = study.learning
    ax.plot(data["pilot_customers"], data["profit_per_1000"], "o", color=UPLIFT, alpha=0.45)
    middle = data.groupby("pilot_customers")["profit_per_1000"].mean()
    ax.plot(middle.index, middle.to_numpy(), color=UPLIFT, linewidth=2)
    ax.axhline(0, color=MUTED, linewidth=1)
    ax.set_xscale("log")
    ax.set_xticks(middle.index, [f"{v:,}" for v in middle.index])
    ax.minorticks_off()
    ax.yaxis.set_major_formatter(lambda v, _: f"{'-' if v < 0 else ''}£{abs(v):,.0f}")
    _save(fig, folder, "pilot_size.png")


def _clean_json(value: object) -> object:
    if isinstance(value, dict):
        return {k: _clean_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean_json(v) for v in value]
    if isinstance(value, float | np.floating):
        return None if math.isnan(value) else round(float(value), 5)
    if isinstance(value, np.integer):
        return int(value)
    return value


def metrics(study: Study) -> dict[str, object]:
    return _clean_json(
        {
            "settings": asdict(study.settings),
            "experiment": asdict(study.experiment),
            "average_effect": asdict(study.average_effect),
            "validation": study.selection.to_dict("records"),
            "chosen": study.chosen,
            "test_qini": study.comparison.to_dict("records"),
            "policies": study.policies.to_dict("records"),
            "calibration_slope": study.calibration,
            "bands": study.bands.to_dict("records"),
            "rules_agreement": study.rules_agreement,
            "observational": study.observational.to_dict("records"),
            "against_truth": study.truth_check,
            "pilot_size": study.learning.groupby("pilot_customers")["profit_per_1000"]
            .mean()
            .to_dict(),
        }
    )


def _table(frame: pd.DataFrame, formats: dict[str, object]) -> str:
    shown = frame.copy()
    for column, pattern in formats.items():
        shown[column] = [("" if pd.isna(v) else pattern.format(v)) for v in shown[column]]
    header = "| " + " | ".join(shown.columns) + " |"
    rule = "|" + "---|" * len(shown.columns)
    body = ["| " + " | ".join(map(str, r)) + " |" for r in shown.itertuples(index=False)]
    return "\n".join([header, rule, *body])


class _Pounds:
    """Format helper that puts the minus sign before the pound sign."""

    def format(self, value: float) -> str:
        return f"{'-' if round(value) < 0 else ''}£{abs(value):,.0f}"


def report(study: Study) -> str:
    pounds = _Pounds()
    effect = study.average_effect
    return f"""# Who should get the retention discount?

Generated by `retention-uplift run` from {study.settings.customers:,} synthetic customers (seed \
{study.settings.seed}).

## The pilot

{study.experiment.offered:,} customers offered, {study.experiment.control:,} left alone. Split \
check p = {study.experiment.split_p_value:.2f}, largest imbalance \
{study.experiment.largest_imbalance:.3f} standard deviations ({study.experiment.worst_feature}).

The offer raises the share who stay by {effect.estimate * 100:.2f} points on average \
(95% interval {effect.low * 100:.2f} to {effect.high * 100:.2f}).

## Cleaning log

{_table(study.cleaning.to_frame(), {"rows": "{:,}"})}

## Choosing a model (validation set)

{_table(study.selection, {"validation_qini": "{:.2f}"})}

Chosen: **{study.chosen}**.

## Ranking quality (test set, {study.settings.bootstrap_rounds} bootstrap rounds)

{
        _table(
            study.comparison.rename(columns={"gain_over_churn_risk": "gain over churn risk"}),
            dict.fromkeys(
                ["qini", "low", "high", "gain over churn risk", "gain_low", "gain_high"], "{:.2f}"
            ),
        )
    }

## Profit (test set, per 1,000 customers, against offering nobody)

{
        _table(
            study.policies,
            {
                "share_offered": "{:.1%}",
                **dict.fromkeys(
                    [
                        "profit_per_1000",
                        "low",
                        "high",
                        "gain_over_risk",
                        "gain_low",
                        "gain_high",
                        "true_profit_per_1000",
                    ],
                    pounds,
                ),
            },
        )
    }

`true_profit_per_1000` uses the known synthetic effects and was not available to any model.

## Predicted against measured effect

Calibration slope {study.calibration:.2f} (1 is ideal).

{
        _table(
            study.bands,
            {
                "customers": "{:,}",
                **dict.fromkeys(
                    ["predicted", "measured", "low", "high", "churn_if_left_alone"], "{:.1%}"
                ),
            },
        )
    }

## The same decision as three questions

A depth-3 tree copies the model's decision for {study.rules_agreement:.1%} of test customers. \
Values are expected pounds gained from an offer.

```text
{study.rules.rstrip()}
```

## What the old call log would have said (points)

{_table(study.observational, dict.fromkeys(["estimate", "low", "high", "true_effect"], "{:+.2f}"))}

## How big did the pilot need to be?

{
        _table(
            study.learning.groupby("pilot_customers", as_index=False)["profit_per_1000"].mean(),
            {"pilot_customers": "{:,}", "profit_per_1000": pounds},
        )
    }
"""


def write_all(study: Study, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    for chart in (
        chart_qini,
        chart_profit,
        chart_bands,
        chart_risk_against_uplift,
        chart_observational,
        chart_learning,
    ):
        chart(study, folder)
    (folder / "metrics.json").write_text(json.dumps(metrics(study), indent=2) + "\n")
    (folder / "report.md").write_text(report(study))
    return sorted(folder.iterdir())

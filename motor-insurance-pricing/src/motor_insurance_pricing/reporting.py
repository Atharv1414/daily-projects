"""Charts, a metrics file and a markdown report, all written from a StudyResult."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .evaluation import lorenz_curve  # noqa: E402
from .pipeline import LOSS, StudyResult, gbm_tuning, glm_relativities, predict  # noqa: E402

# Categorical slots 1-3 of the reference palette, assigned in fixed order to fixed entities.
COLOURS = {"current tariff": "#f47230", "GLM": "#257de0", "GBM": "#00b894", "actual": "#191919"}
MUTED, GRID = "#666666", "#e6e6e6"

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.grid": True,
        "grid.color": GRID,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.axisbelow": True,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "figure.dpi": 130,
    }
)


def _save(fig: plt.Figure, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def plot_lorenz(result: StudyResult, path: Path) -> None:
    test = result.split.test
    preds = predict(result.models, test)
    fig, ax = plt.subplots(figsize=(6, 5))
    for name in ("current tariff", "GLM", "GBM"):
        x, y = lorenz_curve(
            test[LOSS].to_numpy(), preds[name]["pure_premium"], test["exposure"].to_numpy()
        )
        g = result.test_metrics.set_index("model").loc[name, "gini"]
        ax.plot(x, y, color=COLOURS[name], linewidth=2, label=f"{name} (Gini {g:.3f})")
    ax.plot([0, 1], [0, 1], color=MUTED, linewidth=1, linestyle="--", label="random order")
    ax.set_xlabel("share of exposure, cheapest predicted first")
    ax.set_ylabel("share of claims cost")
    ax.set_title("Ordered Lorenz curves, 2025 test year", loc="left", fontweight="bold")
    ax.legend(frameon=False, loc="upper left")
    _save(fig, path)


def plot_double_lift(table: pd.DataFrame, a: str, b: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(
        table["band"],
        table["actual"],
        color=COLOURS["actual"],
        linewidth=2,
        marker="o",
        markersize=7,
        label="actual",
    )
    ax.plot(
        table["band"],
        table["model_a"],
        color=COLOURS[a],
        linewidth=2,
        marker="o",
        markersize=7,
        label=a,
    )
    ax.plot(
        table["band"],
        table["model_b"],
        color=COLOURS[b],
        linewidth=2,
        marker="o",
        markersize=7,
        label=b,
    )
    ax.axhline(1, color=MUTED, linewidth=1)
    ax.set_xticks(table["band"])
    ax.set_xlabel(f"band of {a} / {b} price ratio (equal exposure)")
    ax.set_ylabel("cost relative to average")
    ax.set_title(f"Double lift: {a} vs {b}, 2025", loc="left", fontweight="bold")
    ax.legend(frameon=False)
    _save(fig, path)


def plot_calibration(result: StudyResult, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    for name in ("current tariff", "GLM", "GBM"):
        t = result.calibration[name]
        ax.plot(
            t["band"],
            t["actual_to_expected"],
            color=COLOURS[name],
            linewidth=2,
            marker="o",
            markersize=7,
            label=name,
        )
    ax.axhline(1, color=MUTED, linewidth=1)
    ax.set_xticks(range(1, 11))
    ax.set_xlabel("decile of predicted cost (1 = cheapest)")
    ax.set_ylabel("actual / expected claims cost")
    ax.set_title("Calibration by predicted decile, 2025", loc="left", fontweight="bold")
    ax.legend(frameon=False)
    _save(fig, path)


def plot_mispricing(result: StudyResult, path: Path) -> None:
    t = result.mispricing["age_band"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(t["age_band"], t["actual_to_expected"], color=COLOURS["current tariff"], width=0.6)
    for i, v in enumerate(t["actual_to_expected"]):
        ax.text(i, v + 0.02, f"{v:.2f}", ha="center")
    ax.axhline(1, color=MUTED, linewidth=1)
    ax.set_ylabel("actual / expected under today's tariff")
    ax.set_xlabel("driver age")
    ax.set_title("Where today's tariff misprices, 2025", loc="left", fontweight="bold")
    ax.grid(axis="x", visible=False)
    _save(fig, path)


def plot_dislocation(result: StudyResult, path: Path) -> None:
    t = result.dislocation
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.bar(t["price_change"], t["share_pct"], color=COLOURS["GLM"], width=0.6)
    for i, v in enumerate(t["share_pct"]):
        ax.text(i, v + 0.4, f"{v:.1f}%", ha="center")
    ax.set_ylabel("share of policies (%)")
    ax.set_title(
        "Price change moving to the GLM tariff (revenue-neutral)", loc="left", fontweight="bold"
    )
    ax.tick_params(axis="x", labelsize=8)
    ax.grid(axis="x", visible=False)
    _save(fig, path)


def metrics_payload(result: StudyResult) -> dict:
    return {
        "split": result.split.describe().to_dict("records"),
        "cleaning_log": result.data.log.as_frame().to_dict("records"),
        "large_loss_loading_per_exposure_year": round(result.data.large_loss_loading, 2),
        "validation": result.validation_metrics.round(5).to_dict("records"),
        "test": result.test_metrics.round(5).to_dict("records"),
        "intervals_95pct": {
            k: {"estimate": round(v.estimate, 5), "low": round(v.low, 5), "high": round(v.high, 5)}
            for k, v in result.intervals.items()
        },
        "correlation_with_true_log_frequency": {
            k: round(v, 4) for k, v in result.truth_correlation.items()
        },
        "random_split_policyholder_overlap": round(result.leakage_share, 4),
        "gbm_tuning_validation_deviance": {
            str(k): round(v, 5) for k, v in gbm_tuning(result).items()
        },
        "timings_seconds": {k: round(v, 2) for k, v in result.timings.items()},
    }


def _md(df: pd.DataFrame, digits: int = 3) -> str:
    frame = df.copy()
    for col in frame.columns:
        if pd.api.types.is_float_dtype(frame[col]):
            frame[col] = frame[col].map(lambda v: f"{v:,.{digits}f}")
    head = "| " + " | ".join(map(str, frame.columns)) + " |"
    sep = "|" + "---|" * len(frame.columns)
    rows = ["| " + " | ".join(map(str, r)) + " |" for r in frame.itertuples(index=False)]
    return "\n".join([head, sep, *rows])


def write_report(result: StudyResult, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "lorenz": out_dir / "lorenz.png",
        "double_lift_gbm_glm": out_dir / "double_lift_gbm_glm.png",
        "double_lift_glm_tariff": out_dir / "double_lift_glm_tariff.png",
        "calibration": out_dir / "calibration.png",
        "mispricing": out_dir / "mispricing_by_age.png",
        "dislocation": out_dir / "dislocation.png",
        "metrics": out_dir / "metrics.json",
        "report": out_dir / "report.md",
    }
    plot_lorenz(result, paths["lorenz"])
    plot_double_lift(result.double_lift_gbm_glm, "GBM", "GLM", paths["double_lift_gbm_glm"])
    plot_double_lift(
        result.double_lift_glm_tariff, "GLM", "current tariff", paths["double_lift_glm_tariff"]
    )
    plot_calibration(result, paths["calibration"])
    plot_mispricing(result, paths["mispricing"])
    plot_dislocation(result, paths["dislocation"])
    paths["metrics"].write_text(json.dumps(metrics_payload(result), indent=2))

    rel = glm_relativities(result)
    sections = [
        "# Motor pricing study: results",
        "## Split\n" + _md(result.split.describe()),
        "## Cleaning log\n" + _md(result.data.log.as_frame()),
        "## Test year (2025)\n" + _md(result.test_metrics, 4),
        "## Validation year (2024)\n" + _md(result.validation_metrics, 4),
        "## 95% cluster-bootstrap intervals (test)\n"
        + "\n".join(f"- {k}: {v}" for k, v in result.intervals.items()),
        "## Mispricing under the current tariff\n"
        + "\n\n".join(_md(t) for t in result.mispricing.values()),
        "## Dislocation\n" + _md(result.dislocation, 1),
        "## GLM frequency relativities\n" + _md(rel, 3),
    ]
    paths["report"].write_text("\n\n".join(sections) + "\n")
    return paths


def summary_lines(result: StudyResult) -> list[str]:
    m = result.test_metrics.set_index("model")
    lines = ["model            deviance   gini    A/E    mean pure premium"]
    for name, row in m.iterrows():
        lines.append(
            f"{name:<16} {row.poisson_deviance:.4f}   {row.gini:.3f}  {row.actual_to_expected:.3f}"
            f"  £{row.mean_pure_premium:,.2f}"
        )
    lines.append("")
    lines += [f"{k:<32} {v}" for k, v in result.intervals.items()]
    lines.append("")
    lines.append(
        "correlation with true log frequency: "
        + ", ".join(f"{k} {v:.3f}" for k, v in result.truth_correlation.items())
    )
    lines.append(
        f"random 80/20 split: {result.leakage_share:.1%} of test policies have a "
        "policyholder in training"
    )
    return lines


def format_number(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 100 else f"{value:.3f}"


__all__ = ["write_report", "summary_lines", "metrics_payload", "format_number", "np"]

"""Eight charts, one message each."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .change import ChangeResult
from .clean import Cleaned
from .weights import difference, proportion
from .world import AGE_BANDS, YEARS

BLUE, ORANGE = "#257de0", "#f47230"
INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

plt.rcParams.update(
    {
        "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 11,
        "text.color": INK,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": SOFT,
        "xtick.color": SOFT,
        "ytick.color": SOFT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.axisbelow": True,
        "svg.fonttype": "none",
    }
)


def _start(title: str, subtitle: str, height: float = 4.2, width: float = 8.6):
    figure, axis = plt.subplots(figsize=(width, height), layout="constrained")
    figure.suptitle(title, x=0.012, ha="left", fontsize=14, fontweight="bold")
    axis.set_title(subtitle, loc="left", fontsize=10.5, color=SOFT, pad=12)
    return figure, axis


def _save(figure, folder: Path, name: str) -> Path:
    path = folder / f"{name}.png"
    figure.savefig(path, dpi=130, facecolor="white", metadata={"Software": None})
    plt.close(figure)
    return path


def _dots(axis, labels, rows, colour=BLUE, unit="", places=1):
    """Estimates as dots with 95% bars, top to bottom, each labelled with its value."""
    for y, (value, low, high) in enumerate(rows):
        axis.plot([low, high], [y, y], color=colour, lw=2, solid_capstyle="round")
        axis.plot(value, y, "o", color=colour, ms=9, mec="white", mew=2)
        axis.annotate(
            f"{value:+.{places}f}{unit}" if unit == "" else f"{value:.{places}f}{unit}",
            (value, y), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=10,
            bbox={"fc": "white", "ec": "none", "pad": 0.6},
        )  # fmt: skip
    axis.set_yticks(range(len(labels)), labels, color=INK)
    axis.set_ylim(len(labels) - 0.5, -0.6)
    axis.tick_params(axis="y", length=0)
    axis.spines["left"].set_visible(False)
    axis.grid(axis="x", color=GRID, lw=0.8)


def draw(
    data: Cleaned,
    result: ChangeResult,
    table: pd.DataFrame,
    states: pd.DataFrame,
    runs: pd.DataFrame | None,
    truth: float | None,
    folder: Path,
) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    made = [
        _headline(result, truth, folder),
        _steps(result, folder),
        _trial(data, folder),
        _who_answers(data, folder),
        _league(table, result, folder),
        _chances(table, folder),
        _repairs(states, folder),
    ]
    if runs is not None:
        made.append(_study(runs, folder))
    return made


def _headline(result: ChangeResult, truth, folder):
    figure, axis = _start(
        "Most of the fall disappears once the switch to online is allowed for",
        "Change in overall satisfaction, 2024-25 to 2025-26, percentage points, with 95% intervals",
        3.5,
    )
    changes = [result.raw_change, result.weighted_change, result.adjusted_change]
    rows = [(100 * c.value, 100 * c.low, 100 * c.high) for c in changes]
    labels = ["As reported", "Weighted to match tenants", "Weighted, and all as if by phone"]
    _dots(axis, labels, rows)
    axis.axvline(0, color=INK, lw=1)
    if truth is not None:
        axis.axvline(100 * truth, color=ORANGE, lw=1.5, ls=(0, (4, 3)))
        axis.annotate(
            f"True change in this made-up landlord: {100 * truth:+.1f}",
            (100 * truth, -0.55), xytext=(-6, 0), textcoords="offset points",
            ha="right", va="top", fontsize=9.5, color=SOFT,
        )  # fmt: skip
    return _save(figure, folder, "1_headline")


def _steps(result: ChangeResult, folder):
    before, after = (100 * result.raw[y].value for y in YEARS)
    parts = [100 * p for p in result.steps["points"]]
    figure, axis = _start(
        "How the question was asked explains most of the drop",
        "Tenants satisfied overall, %. The axis starts at 55.",
    )
    level = before
    axis.bar(0, before - 55, bottom=55, width=0.55, color=BLUE)
    axis.text(0, before + 0.4, f"{before:.1f}", ha="center")
    for x, part in enumerate(parts, 1):
        axis.bar(x, abs(part), bottom=min(level, level + part), width=0.55, color=ORANGE)
        axis.plot([x - 1 + 0.275, x - 0.275], [level, level], color=AXIS, lw=1)
        axis.text(x, max(level, level + part) + 0.4, f"{part:+.1f}", ha="center")
        level += part
    axis.plot([3.275, 3.725], [level, level], color=AXIS, lw=1)
    axis.bar(4, after - 55, bottom=55, width=0.55, color=BLUE)
    axis.text(4, after + 0.4, f"{after:.1f}", ha="center")
    names = [
        "2024-25\nas reported",
        "Who\nanswered",
        "How they\nwere asked",
        "Change\nthat is left",
    ]
    axis.set_xticks(range(5), [*names, "2025-26\nas reported"], color=INK)
    axis.set_ylim(55, 74)
    axis.grid(axis="y", color=GRID, lw=0.8)
    axis.tick_params(axis="x", length=0)
    return _save(figure, folder, "2_where_the_fall_came_from")


def _trial(data: Cleaned, folder):
    trial = data.answers[data.answers["in_trial"]]
    labels, rows = [], []
    for name, group in [("Everyone in the trial", trial), *trial.groupby("age_band")]:
        online = proportion(group.loc[group["mode"] == "online", "satisfied"])
        phone = proportion(group.loc[group["mode"] == "phone", "satisfied"])
        gap = difference(online, phone)
        labels.append(f"{name} (n={gap.responses:,})")
        rows.append((100 * gap.value, 100 * gap.low, 100 * gap.high))
    figure, axis = _start(
        "The same kind of tenant sounds unhappier on a form",
        "Online minus phone, points, among tenants split at random, with 95% intervals",
        4.4,
    )
    _dots(axis, labels, rows)
    axis.axvline(0, color=INK, lw=1)
    return _save(figure, folder, "3_random_trial")


def _who_answers(data: Cleaned, folder):
    invited = data.invitations.merge(data.homes, on=["home_id", "year"])
    replied = data.answers[["home_id", "year"]].assign(replied=1)
    joined = invited.merge(replied, on=["home_id", "year"], how="left").fillna({"replied": 0})
    rate = 100 * joined.groupby(["age_band", "mode"])["replied"].mean().unstack()
    rate = rate.reindex(AGE_BANDS)
    figure, axis = _start(
        "Phone calls reach older tenants best; the form reaches everyone about equally",
        "Share of those invited who answered, %, by age of tenant",
    )
    for mode, colour in (("phone", BLUE), ("online", ORANGE)):
        axis.plot(rate.index, rate[mode], color=colour, lw=2, marker="o", ms=8, mec="white", mew=2)
        axis.annotate(
            f"{mode.capitalize()} {rate[mode].iloc[-1]:.0f}%", (4, rate[mode].iloc[-1]),
            xytext=(10, 0), textcoords="offset points", va="center",
        )  # fmt: skip
    axis.set_ylim(0, None)
    axis.set_xlim(-0.2, 4.7)
    axis.grid(axis="y", color=GRID, lw=0.8)
    return _save(figure, folder, "4_who_answers")


def _league(table: pd.DataFrame, result: ChangeResult, folder):
    figure, axis = _start(
        "Only a few neighbourhoods can be told apart",
        "Satisfied overall in 2025-26, %, worst first. Bars are 95% intervals, as if all by phone.",
        6.8,
    )
    y = np.arange(len(table))
    axis.hlines(y, 100 * table["low"], 100 * table["high"], color=BLUE, lw=2)
    axis.plot(100 * table["modelled"], y, "o", color=BLUE, ms=9, mec="white", mew=2, label="Model")
    axis.plot(
        100 * table["simple"], y, "D", color=ORANGE, ms=6, label="Simple average, as reported"
    )
    average = 100 * result.adjusted[YEARS[1]].value
    axis.axvline(average, color=AXIS, lw=1)
    axis.annotate(
        f"All homes {average:.0f}%", (average, len(table) - 0.45), xytext=(5, 0),
        textcoords="offset points", fontsize=9.5, color=SOFT, va="center",
    )  # fmt: skip
    axis.set_yticks(y, [f"{n} (n={r})" for n, r in table["responses"].items()], color=INK)
    axis.set_ylim(len(table), -0.7)
    axis.tick_params(axis="y", length=0)
    axis.spines["left"].set_visible(False)
    axis.grid(axis="x", color=GRID, lw=0.8)
    axis.legend(frameon=False, loc="upper right")
    return _save(figure, folder, "5_neighbourhoods")


def _chances(table: pd.DataFrame, folder):
    top = table.sort_values("chance_in_worst", ascending=False)
    top = top[top["chance_in_worst"] >= 0.01]
    figure, axis = _start(
        "One place is almost certainly in the bottom three. The rest is unclear.",
        "Chance that each neighbourhood is truly among the three worst, %",
        4.6,
    )
    axis.barh(top.index, 100 * top["chance_in_worst"], height=0.6, color=BLUE)
    for i, value in enumerate(100 * top["chance_in_worst"]):
        axis.text(value + 1, i, ">99" if value > 99 else f"{value:.0f}", va="center")
    axis.invert_yaxis()
    axis.set_xlim(0, 106)
    axis.tick_params(axis="y", length=0, labelcolor=INK)
    axis.grid(axis="x", color=GRID, lw=0.8)
    return _save(figure, folder, "6_chance_of_bottom_three")


def _repairs(states: pd.DataFrame, folder):
    names = {
        "none": "No repair needed",
        "on time": "All repairs on time",
        "late": "A repair finished late",
        "still open": "A repair open past its target",
    }
    figure, axis = _start(
        "Tenants with late repairs are far less satisfied. Prompt repairs cost nothing.",
        "Predicted satisfaction for the same mix of homes, %, by the last six months of repairs",
        3.8,
    )
    labels = [f"{names[k]}\n({int(row.homes):,} homes)" for k, row in states.iterrows()]
    rows = [(100 * r.satisfied, 100 * r.low, 100 * r.high) for r in states.itertuples()]
    _dots(axis, labels, rows, unit="%", places=0)
    return _save(figure, folder, "7_repairs")


def _study(runs: pd.DataFrame, folder):
    figure, axis = _start(
        f"In {len(runs)} made-up worlds, the adjusted answer lands on the truth",
        "How far each estimate of the change was from the true change, points",
    )
    edges = np.arange(-14, 8.5, 0.5)
    for column, colour, name in (
        ("raw_error", ORANGE, "As reported"),
        ("adjusted_error", BLUE, "Adjusted"),
    ):
        values = 100 * runs[column]
        axis.hist(values, edges, color=colour, rwidth=0.88, alpha=0.9)
        axis.annotate(
            f"{name}\naverage {values.mean():+.1f}".replace("-0.0", "0.0"), (values.mean(), 0.98),
            xycoords=("data", "axes fraction"), ha="center", va="top",
        )  # fmt: skip
    axis.axvline(0, ymax=0.8, color=INK, lw=1)
    axis.set_ylim(0, axis.get_ylim()[1] * 1.25)
    axis.set_ylabel("Worlds")
    axis.grid(axis="y", color=GRID, lw=0.8)
    return _save(figure, folder, "8_repeated_worlds")

"""Five charts. Blue is the thing being looked at, grey is the comparison, orange is a problem."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import capacity
from . import config as c
from .pipeline import Results

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9a9a9a"
INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def _figure(title: str, subtitle: str, height: float = 4.6):
    fig, ax = plt.subplots(figsize=(8.6, height), dpi=130)
    fig.subplots_adjust(top=1 - 0.95 / height, bottom=0.62 / height, left=0.09, right=0.96)
    fig.text(0.02, 1 - 0.30 / height, title, fontsize=13.5, fontweight="bold", color=INK)
    fig.text(0.02, 1 - 0.56 / height, subtitle, fontsize=9.5, color=SOFT)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=SOFT, length=0, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, folder: Path, name: str) -> Path:
    path = folder / f"{name}.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


def _k(x: float) -> str:
    return f"£{x / 1e3:,.0f}k"


def pilot_chart(r: Results, folder: Path) -> Path:
    std = r.panel[r.panel["tier"] == "standard"]
    g = std.groupby(["pilot_centre", "month"])[["leavers", "members"]].sum()
    rate = (g["leavers"] / g["members"]).unstack(0)
    rate = rate.rolling(3, min_periods=1).mean()
    x = rate.index.to_timestamp()
    p = r.pilot
    fig, ax = _figure(
        "Standard churn rose more at the pilot centres, but not by as much as it looks",
        f"Monthly Standard churn, 3-month average. Difference in differences: "
        f"+{p.churn_ratio.point - 1:.0%} (95% CI +{p.churn_ratio.low - 1:.0%} to "
        f"+{p.churn_ratio.high - 1:.0%}); before and after alone: +{r.naive_ratio - 1:.0%}",
    )
    ax.plot(x, rate[False], color=GREY, lw=2, label="Other three centres (still £36)")
    ax.plot(x, rate[True], color=BLUE, lw=2.4, label="Pilot centres (£39 from July 2025)")
    top = ax.get_ylim()[1]
    for when, text, y, ha in (
        (c.PILOT_START, "Pilot starts ", top, "right"),
        ("2025-09", " Budget gym opens", top, "left"),
    ):
        t = pd.Period(when, "M").to_timestamp()
        ax.axvline(t, color=AXIS, lw=1, ls="--")
        ax.text(t, y, text, color=SOFT, fontsize=8.5, va="top", ha=ha)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.1%}")
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    return _save(fig, folder, "pilot")


def peaks_chart(r: Results, folder: Path) -> Path:
    u = r.utilisation_today[r.utilisation_today["day_type"] == "weekday"]
    worst = r.peaks_today["centre"].iloc[0]
    fig, ax = _figure(
        f"{worst} is over capacity on an average weekday evening",
        f"People on the gym floor as a share of capacity, average weekday in {c.SWIPE_MONTH}",
    )
    for centre, g in u.groupby("centre"):
        hot = centre == worst
        ax.plot(
            g["hour"],
            g["utilisation"],
            color=ORANGE if hot else GREY,
            lw=2.6 if hot else 1.3,
            label=centre if hot else None,
            zorder=3 if hot else 2,
        )
    ax.axhline(c.MAX_PEAK_UTILISATION, color=INK, lw=0.9, ls=":")
    ax.text(6, c.MAX_PEAK_UTILISATION + 0.015, f"limit {c.MAX_PEAK_UTILISATION:.0%}", fontsize=8.5, color=INK)
    ax.set_xticks(list(c.OPEN_HOURS)[::2], [f"{h:02d}:00" for h in c.OPEN_HOURS[::2]])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    return _save(fig, folder, "peaks")


def options_chart(r: Results, folder: Path) -> Path:
    passing = [a.projection.option.code for a in r.appraisals if a.passes]
    title = (
        f"Only option {passing[0]} closes the gap without a crowded gym or fewer concessions"
        if len(passing) == 1
        else f"{len(passing) or 'No'} options meet all three criteria"
    )
    fig, ax = _figure(
        title,
        f"Extra membership income over 12 months against holding prices; the gap is {_k(c.FUNDING_GAP)}",
        height=4.8,
    )
    fig.subplots_adjust(left=0.34)
    rows = list(reversed(r.appraisals))
    labels = [f"{a.projection.option.code}. {a.projection.option.name}" for a in rows]
    values = [a.extra_income for a in rows]
    colours = [BLUE if a.passes else GREY for a in rows]
    ax.barh(labels, values, color=colours, height=0.6)
    ax.axvline(c.FUNDING_GAP, color=INK, lw=0.9, ls=":")
    ax.text(c.FUNDING_GAP, len(rows) - 0.45, " funding gap", fontsize=8.5, color=INK)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID)
    for i, a in enumerate(rows):
        text = "meets all three" if a.passes else "fails: " + ", ".join(a.fails)
        ax.text(
            max(a.extra_income, 0) + 3000,
            i,
            f"{_k(a.extra_income)}  {text}",
            va="center",
            fontsize=8.5,
            color=INK if a.passes else SOFT,
        )
    ax.set_xlim(0, max(values) * 1.6)
    ax.xaxis.set_major_formatter(lambda v, _: _k(v))
    ax.tick_params(axis="y", colors=INK)
    return _save(fig, folder, "options")


def stanbury_chart(r: Results, folder: Path) -> Path:
    worst = r.peaks_today["centre"].iloc[0]
    rec = r.focus
    hold = r.appraisals[0]
    fig, ax = _figure(
        f"Option {rec.projection.option.code} "
        + (
            f"brings the {worst} evening peak under the limit"
            if rec.peak_ok
            else f"eases the {worst} evening peak, but not to the limit"
        ),
        f"Weekday gym use at {worst} a year from now: hold prices against option "
        f"{rec.projection.option.code}",
    )
    for a, colour, label in (
        (hold, GREY, "A. Hold prices"),
        (rec, BLUE, f"{rec.projection.option.code}. {rec.projection.option.name}"),
    ):
        u = capacity.utilisation(r.rates, a.projection.end_stock)
        u = u[(u["centre"] == worst) & (u["day_type"] == "weekday")]
        ax.plot(u["hour"], u["utilisation"], color=colour, lw=2.4, label=label)
    ax.axhline(c.MAX_PEAK_UTILISATION, color=INK, lw=0.9, ls=":")
    ax.set_xticks(list(c.OPEN_HOURS)[::2], [f"{h:02d}:00" for h in c.OPEN_HOURS[::2]])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    return _save(fig, folder, "stanbury")


def tornado_chart(r: Results, folder: Path) -> Path:
    t = r.tornado
    centre = float(t["centre"].iloc[0])
    code = r.focus.projection.option.code
    fig, ax = _figure(
        f"What option {code}'s income depends on",
        "Extra income over 12 months with each assumption at the end of its range, the rest held",
        height=4.0,
    )
    fig.subplots_adjust(left=0.3)
    for i, row in enumerate(t.itertuples()):
        ax.barh(i, row.high - row.low, left=row.low, color=BLUE, height=0.55)
    ax.axvline(centre, color=INK, lw=1)
    ax.axvline(c.FUNDING_GAP, color=ORANGE, lw=1, ls=":")
    ax.text(c.FUNDING_GAP, len(t) - 0.4, " funding gap", color=ORANGE, fontsize=8.5)
    span = float(t["high"].max() - t["low"].min())
    ax.set_xlim(min(float(t["low"].min()), c.FUNDING_GAP) - 0.08 * span, float(t["high"].max()) + 0.05 * span)
    ax.set_yticks(range(len(t)), t["assumption"])
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID)
    ax.xaxis.set_major_formatter(lambda v, _: _k(v))
    ax.tick_params(axis="y", colors=INK)
    return _save(fig, folder, "tornado")


def build(r: Results, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return [f(r, folder) for f in (pilot_chart, peaks_chart, options_chart, stanbury_chart, tornado_chart)]

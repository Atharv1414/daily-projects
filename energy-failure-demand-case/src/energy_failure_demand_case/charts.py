"""Seven charts. One colour per meaning: blue is the plan or the norm, orange is what goes wrong."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from . import config as c
from .pipeline import Results

BLUE, ORANGE = "#257de0", "#f47230"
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
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, folder: Path, name: str) -> Path:
    path = folder / f"{name}.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


def causes(r: Results, folder: Path) -> Path:
    table = r.causes.sort_values(["failure", "minutes"], ascending=[False, False])
    first = table["problems"] * table["first_minutes"] / 60
    total = table["minutes"] / 60
    fig, ax = _figure(
        "Six failures take up most of the working year",
        "Adviser hours a year by cause, first contacts and repeats",
        5.4,
    )
    fig.subplots_adjust(left=0.31)
    y = np.arange(len(table)) + np.where(table["failure"], 0, 0.7)
    ax.barh(y, first, 0.62, color=BLUE, edgecolor="white", linewidth=1.5, label="First contact")
    ax.barh(
        y,
        total - first,
        0.62,
        left=first,
        color=ORANGE,
        edgecolor="white",
        linewidth=1.5,
        label="Repeats",
    )
    for at, value in zip(y, total, strict=True):
        ax.text(value + 90, at, f"{value:,.0f}", va="center", fontsize=9, color=INK)
    ax.set_yticks(y, table["label"], color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, total.max() * 1.12)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    edge = total.max() * 1.11
    ax.text(edge, y[5] + 0.1, "caused by us", ha="right", color=SOFT, fontsize=9.5, style="italic")
    ax.text(
        edge,
        y[-1] + 0.1,
        "what we're here for",
        ha="right",
        color=SOFT,
        fontsize=9.5,
        style="italic",
    )
    ax.legend(frameon=False, fontsize=9, loc="upper center", ncols=2, bbox_to_anchor=(0.35, -0.01))
    return _save(fig, folder, "causes")


def window(r: Results, folder: Path) -> Path:
    fig, ax = _figure(
        f"After {r.window.days} days, another contact is probably a coincidence",
        "Chance of another contact, by days since the last (seven-day average)",
    )
    hazard = r.window.hazard.rolling(7, center=True, min_periods=4).mean() * 100
    ax.plot(hazard.index, hazard, color=BLUE, linewidth=2)
    level = r.window.background * 100
    ax.axhline(level, color=SOFT, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(89, level + 0.06, "background: unrelated contacts", ha="right", fontsize=9, color=SOFT)
    ax.axvline(r.window.days, color=ORANGE, linewidth=2)
    ax.text(
        r.window.days + 1.2,
        hazard.max() * 0.9,
        f"twice the background\nat {r.window.days} days",
        fontsize=9.5,
        color=INK,
        va="top",
    )
    ax.set_xlabel("Days since the last contact", color=SOFT, fontsize=9)
    ax.yaxis.set_major_formatter("{x:.1f}%")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_xlim(0, 90)
    ax.set_ylim(0)
    return _save(fig, folder, "window")


def pilot(r: Results, folder: Path) -> Path:
    first = r.contacts[
        (r.contacts["attempt"] == 1)
        & r.contacts["customer_id"].notna()
        & (r.contacts["date"] >= np.datetime64(c.PILOT_START))
        & (r.contacts["date"] <= r.contacts["date"].max() - np.timedelta64(r.window.days, "D"))
    ]
    length = r.contacts.groupby("problem_id").size()
    back = first["problem_id"].map(length).gt(1).groupby(first["team"]).mean() * 100
    minutes = first.groupby("team")["handle_minutes"].mean()
    is_pilot = back.index.isin(c.PILOT_TEAMS)
    fig, ax = _figure(
        "Case ownership works, and it takes longer",
        "Each dot is a team, July to November. Calls go to whoever is free",
    )
    ax.scatter(
        minutes[~is_pilot],
        back[~is_pilot],
        s=62,
        color=BLUE,
        edgecolor="white",
        linewidth=1.5,
        label="Other teams (18)",
    )
    ax.scatter(
        minutes[is_pilot],
        back[is_pilot],
        s=62,
        color=ORANGE,
        edgecolor="white",
        linewidth=1.5,
        marker="D",
        label="Ownership pilot (6)",
    )
    ax.set_xlabel("Average minutes for a first contact", color=SOFT, fontsize=9)
    ax.set_ylabel("Problems that came back", color=SOFT, fontsize=9)
    ax.yaxis.set_major_formatter("{x:.0f}%")
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_ylim(0, back.max() * 1.15)
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    return _save(fig, folder, "pilot")


def staffing(r: Results, folder: Path) -> Path:
    curve = r.base.curve
    fig, ax = _figure(
        "Cutting work by a fifth frees less than a fifth of the team",
        "Advisers needed to answer 80% of calls in 30 seconds",
    )
    x = np.linspace(0.6, 1.0, 60)
    ax.plot(x * 100, curve(x), color=BLUE, linewidth=2)
    ax.plot(x * 100, x * r.base.staff, color=SOFT, linewidth=1.5, linestyle=(0, (4, 3)))
    ax.text(68, float(curve(0.68)) + 1.6, "with a queue", ha="right", color=INK, fontsize=9.5)
    ax.text(70, 0.70 * r.base.staff - 2.0, "simple division", color=INK, fontsize=9.5)
    ax.set_xlabel("Workload, as a share of today's", color=SOFT, fontsize=9)
    ax.xaxis.set_major_formatter("{x:.0f}%")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_ylim(20, 52)
    return _save(fig, folder, "staffing")


def day(r: Results, folder: Path) -> Path:
    from .staffing import agents_needed

    hours = c.OPEN_HOUR + np.arange(c.SLOTS_PER_DAY) / 2
    fig, ax = _figure(
        "A January Monday needs three times the advisers of a July Friday",
        "Advisers on the phones, by half hour",
    )
    for month, weekday, label, color in (
        (0, 0, "Mondays in January", ORANGE),
        (6, 4, "Fridays in July", BLUE),
    ):
        need = [
            agents_needed(x, r.profile.call_minutes)
            for x in r.profile.calls_per_hour[month, weekday]
        ]
        ax.step(np.append(hours, 18), [*need, need[-1]], where="post", color=color, linewidth=2)
        ax.text(hours[5], max(need) + 1.2, label, fontsize=9.5, color=INK)
    ax.set_xticks(range(8, 19, 2), [f"{h}:00" for h in range(8, 19, 2)])
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_ylim(0, 70)
    top = max(agents_needed(x, r.profile.call_minutes) for x in r.profile.calls_per_hour[0, 0])
    ax.set_ylim(0, top * 1.18)
    return _save(fig, folder, "day")


def options(r: Results, folder: Path) -> Path:
    table = r.risk.table
    fig, ax = _figure(
        "Fixing the causes is worth most. The chatbot never pays",
        "Five-year net present value: middle estimate and the range that covers 90% of simulations",
        3.8,
    )
    fig.subplots_adjust(left=0.2)
    names = {o.id: o.name for o in c.OPTIONS}
    for y, (key, row) in enumerate(table.iterrows()):
        chosen = r.recommended is not None and key == r.recommended.id
        color = BLUE if chosen else "#84b9f3"
        ax.plot(
            [row["p5"] / 1e3, row["p95"] / 1e3],
            [y, y],
            color=color,
            linewidth=7,
            solid_capstyle="round",
        )
        ax.scatter(row["p50"] / 1e3, y, s=70, color=INK, zorder=3, edgecolor="white", linewidth=1.5)
        ax.text(
            row["p50"] / 1e3,
            y - 0.27,
            f"£{row['p50'] / 1e3:,.0f}k".replace("£-", "-£"),
            ha="center",
            fontsize=9,
            color=INK,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1},
        )
    ax.axvline(0, color=INK, linewidth=1)
    ax.set_yticks(range(len(table)), [names[k] for k in table.index], color=INK)
    ax.set_ylim(len(table) - 0.5, -0.6)
    ax.xaxis.set_major_formatter(lambda x, _: f"£{x:,.0f}k".replace("£-", "-£"))
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    return _save(fig, folder, "options")


def tornado(r: Results, folder: Path) -> Path:
    option = r.recommended or c.OPTIONS[1]
    centre = r.options.loc[option.id, "npv"] / 1e3
    fig, ax = _figure(
        "What the answer depends on",
        f"Net present value of {option.name} with one assumption moved at a time",
        3.9,
    )
    fig.subplots_adjust(left=0.37)
    for y, (_, row) in enumerate(r.tornado.iterrows()):
        for value, color in ((row["low"] / 1e3, ORANGE), (row["high"] / 1e3, BLUE)):
            ax.barh(y, value - centre, left=centre, height=0.55, color=color, edgecolor="white")
            if abs(value - centre) > 1:
                side = "right" if value < centre else "left"
                ax.text(
                    value + (-8 if value < centre else 8),
                    y,
                    f"£{value:,.0f}k",
                    va="center",
                    ha=side,
                    fontsize=9,
                    color=INK,
                )
    for y, (_, row) in enumerate(r.tornado.iterrows()):
        if abs(row["high"] - row["low"]) < 1000:
            ax.text(centre + 8, y, "makes no difference", va="center", fontsize=9, color=SOFT)
    ax.axvline(centre, color=INK, linewidth=1)
    ax.set_yticks(range(len(r.tornado)), r.tornado.index, color=INK)
    ax.invert_yaxis()
    low, high = r.tornado["low"].min() / 1e3, r.tornado["high"].max() / 1e3
    pad = (high - low) * 0.18
    ax.set_xlim(low - pad, high + pad)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    return _save(fig, folder, "tornado")


def draw_all(r: Results, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return [f(r, folder) for f in (causes, window, pilot, staffing, day, options, tornado)]

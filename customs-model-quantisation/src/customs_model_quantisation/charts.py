"""The figures in the README, drawn from ``metrics.json`` and nothing else."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, LogNorm  # noqa: E402

SURFACE, INK, SOFT, GRID = "#ffffff", "#191919", "#666666", "#e7e7e7"
BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#00b894"
BLUES = LinearSegmentedColormap.from_list("blues", ["#cce3fd", "#84b9f3", "#257de0", "#0e3d7e"])


def _axes(width: float, height: float) -> tuple[Any, Axes]:
    plt.rcParams.update({"font.size": 11, "axes.edgecolor": GRID, "text.color": INK})
    fig, ax = plt.subplots(figsize=(width, height), facecolor=SURFACE, layout="constrained")
    ax.set_facecolor(SURFACE)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(colors=SOFT, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _title(ax: Axes, title: str, subtitle: str) -> None:
    ax.set_title(f"{title}\n", loc="left", fontsize=14, fontweight="bold", color=INK)
    ax.text(0, 1.03, subtitle, transform=ax.transAxes, color=SOFT, fontsize=10.5)


def changed_answers(metrics: dict[str, Any], path: Path) -> None:
    """Rounding against GPTQ at the same widths."""
    rows = {row["name"]: row for row in metrics["models"]}
    fig, ax = _axes(7.6, 4.4)
    widths = [4, 3, 2]
    for label, start, colour, side in (
        ("Rounded", "Rounded", ORANGE, 1),
        ("GPTQ", "GPTQ", BLUE, -1),
    ):
        values = [100 * rows[f"{start}, {b} bits"]["messy"]["flips"] for b in widths]
        ax.plot(widths, values, color=colour, linewidth=2, marker="o", markersize=8, label=label)
        for b, v in zip(widths, values, strict=True):
            ax.annotate(
                f"{v:.1f}%",
                (b, v),
                (0, 11 * side),
                textcoords="offset points",
                ha="center",
                va="center",
                color=INK,
            )
    ax.set_xlim(4.25, 1.75)
    ax.set_xticks(widths, [f"{b} bits" for b in widths])
    ax.set_ylim(-0.6, None)
    ax.yaxis.set_major_formatter("{x:.0f}%")
    ax.legend(frameon=False, loc="upper left")
    _title(
        ax,
        "GPTQ changes far fewer answers",
        "Share of answers that differ from the full model's, messy lines",
    )
    fig.savefig(path, dpi=150)
    plt.close(fig)


def size_against_accuracy(metrics: dict[str, Any], path: Path) -> None:
    rows = {row["name"]: row for row in metrics["models"]}
    picks = [
        ("Full, 32 bits", "Full model", ORANGE, (0, -17), "center"),
        ("Rounded, 8 bits, one scale", "8 bits", BLUE, (9, -4), "left"),
        ("GPTQ, 4 bits", "4 bits", BLUE, (9, -4), "left"),
        ("GPTQ, 3 bits", "3 bits", BLUE, (0, -16), "center"),
        (metrics["shipped"], "Mixed", BLUE, (0, 11), "center"),
        ("GPTQ, 2 bits", "2 bits", BLUE, (-9, -4), "right"),
    ]
    fig, ax = _axes(7.6, 4.4)
    for name, label, colour, offset, align in picks:
        row = rows[name]
        x, y = row["bytes"] / 1024, 100 * row["messy"]["exact"]
        ax.scatter(x, y, s=80, color=colour, edgecolor=SURFACE, linewidth=2, zorder=3)
        ax.annotate(label, (x, y), offset, textcoords="offset points", ha=align, color=INK)
    for row, label in zip(metrics["baselines"], ("Linear, 32 bits", "Linear, 8 bits"), strict=True):
        x, y = row["bytes"] / 1024, 100 * row["messy"]["exact"]
        ax.scatter(x, y, s=80, color=GREEN, edgecolor=SURFACE, linewidth=2, zorder=3)
        ax.annotate(label, (x, y), (0, -17), textcoords="offset points", ha="center", color=INK)
    ax.set_xscale("log")
    ax.set_xlim(170, 11000)
    ax.set_xticks([250, 500, 1000, 2000, 5000], ["250 KB", "500 KB", "1 MB", "2 MB", "5 MB"])
    ax.minorticks_off()
    ax.set_ylim(96, 100)
    ax.set_yticks(range(96, 101))
    ax.yaxis.set_major_formatter("{x:.0f}%")
    _title(
        ax,
        "Over eight times smaller for the same accuracy, and still second",
        "Exact answers on messy lines, against size. The scale starts at 96%.",
    )
    fig.savefig(path, dpi=150)
    plt.close(fig)


def layer_drift(metrics: dict[str, Any], path: Path) -> None:
    drift, chosen = metrics["layer_drift"], metrics["lean_bits"]
    names = list(drift)
    widths = ["2", "3", "4", "5", "6"]
    fig, ax = _axes(7.6, 5.2)
    ax.grid(False)
    table = [[max(drift[n][b], 1e-6) for b in widths] for n in names]
    ax.imshow(table, cmap=BLUES, norm=LogNorm(1e-6, 2e-3), aspect="auto")
    for y, name in enumerate(names):
        for x, bits in enumerate(widths):
            value = table[y][x] * 1e6
            dark = table[y][x] > 6e-5
            mark = "  ●" if chosen[name] == int(bits) else ""
            ax.text(
                x,
                y,
                (f"{value:,.0f}" if value >= 5 else "<5") + mark,
                ha="center",
                va="center",
                color="white" if dark else INK,
            )
    ax.set_xticks(range(len(widths)), [f"{b} bits" for b in widths])
    ax.set_yticks(range(len(names)), names)
    for edge in range(1, len(widths)):
        ax.axvline(edge - 0.5, color=SURFACE, linewidth=2)
    for edge in range(1, len(names)):
        ax.axhline(edge - 0.5, color=SURFACE, linewidth=2)
    _title(
        ax,
        "The first attention layer minds most",
        "Drift in millionths of a nat, one layer packed at a time. ● is the width shipped.",
    )
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_all(metrics: dict[str, Any], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for draw in (size_against_accuracy, changed_answers, layer_drift):
        path = folder / f"{draw.__name__.replace('_', '-')}.png"
        draw(metrics, path)
        made.append(path)
    return made

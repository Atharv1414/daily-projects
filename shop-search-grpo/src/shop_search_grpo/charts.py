"""Draws the three pictures in the README from ``results.json``."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, SOFT, GRID = "#191919", "#666666", "#e3e3e3"
BLUE, ORANGE, QUIET = "#257de0", "#f47230", "#b5b5b5"
ORDER = (
    "phrase book",
    "labels only",
    "labels, longer",
    "GRPO",
    "keep what worked",
    "keep, then GRPO",
    "every search labelled",
)
OUTCOMES = {"GRPO", "keep what worked", "keep, then GRPO"}


def _tidy(ax: plt.Axes) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=SOFT, length=0)


def _methods(result: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.6, 4))
    names = ORDER[::-1]
    for y, name in enumerate(names):
        row = result["methods"][name]
        ax.barh(y, 100 * row["exact"], 0.58, color=BLUE if name in OUTCOMES else QUIET)
        if len(row["exact_by_seed"]) > 1:
            ax.scatter([100 * v for v in row["exact_by_seed"]], [y] * 3, s=14, color=INK, zorder=3)
        end = max(row["exact_by_seed"])
        ax.text(100 * end + 1.5, y, f"{100 * row['exact']:.0f}%", va="center", color=INK)
    ax.set_yticks(range(len(names)), names, color=INK)
    ax.set_xlim(0, 108)
    ax.set_xticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
    ax.set_title(
        "Searches that show exactly the right products", loc="left", color=INK, weight="bold"
    )
    fig.text(
        0.01,
        0.01,
        "Blue: learned from what shoppers were happy with. Dots: three training runs.",
        color=SOFT,
        size=9,
    )
    _tidy(ax)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _wording(result: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    names = [n for n in ORDER if n != "labels, longer"][::-1]
    groups = (
        ("everyday words only", QUIET, "Everyday words"),
        ("some loose words", BLUE, "Loose words"),
    )
    for y, name in enumerate(names):
        values = [100 * result["methods"][name]["groups"][g] for g, _, _ in groups]
        ax.plot(values, [y, y], color=GRID, lw=2, zorder=1)
        for value, (_, colour, _) in zip(values, groups, strict=True):
            ax.scatter(value, y, s=90, color=colour, edgecolor="white", linewidth=2, zorder=3)
        ax.text(values[1] - 2.5, y, f"{values[1]:.0f}%", va="center", ha="right", color=INK)
    for _, colour, label in groups:
        ax.scatter([], [], s=70, color=colour, label=label)
    ax.set_yticks(range(len(names)), names, color=INK)
    ax.set_xlim(-6, 104)
    ax.set_xticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_title(
        "Exactly right, by how the search was worded", loc="left", color=INK, weight="bold", pad=28
    )
    ax.legend(frameon=False, ncols=2, loc="lower left", bbox_to_anchor=(-0.01, 1), labelcolor=INK)
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _noise(result: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    base = str(result["plan"]["noise"])
    table = dict(result["noise"])
    table[base] = {
        m: result["methods"][m]["exact_by_seed"][0] for m in ("GRPO", "keep what worked")
    }
    levels = sorted(table, key=float)
    for method, colour in (("GRPO", BLUE), ("keep what worked", ORANGE)):
        xs, ys = [100 * float(k) for k in levels], [100 * table[k][method] for k in levels]
        ax.plot(xs, ys, color=colour, lw=2, marker="o", ms=8, mec="white", mew=2, label=method)
        ax.text(xs[-1] + 1, ys[-1], f"{method} {ys[-1]:.0f}%", va="center", color=INK)
    ax.set_xlim(-2, 66)
    ax.set_ylim(0, 100)
    ax.set_xticks([100 * float(k) for k in levels], [f"{100 * float(k):.0f}%" for k in levels])
    ax.set_yticks(range(0, 101, 25), [f"{t}%" for t in range(0, 101, 25)])
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_xlabel("Shoppers who left with something they did not search for", color=SOFT)
    ax.set_title("Exactly right, as feedback gets worse", loc="left", color=INK, weight="bold")
    _tidy(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_charts(result: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10.5})
    _methods(result, out / "methods.png")
    _wording(result, out / "wording.png")
    _noise(result, out / "noise.png")

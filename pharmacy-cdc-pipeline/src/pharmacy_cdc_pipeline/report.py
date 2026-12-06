"""Charts for the README: replication lag per round and daily dispensing from the gold layer."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from . import marts  # noqa: E402
from .scenario import ScenarioResult  # noqa: E402

INK = "#1f2933"
ACCENT = "#0b7285"
MUTED = "#adb5bd"
WARN = "#e8590c"


def write_charts(result: ScenarioResult, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return [
        _rounds_chart(result, folder / "rounds.png"),
        _dispensing_chart(result, folder / "dispensing.png"),
    ]


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=INK, labelsize=9)
    ax.grid(axis="y", color="#e9ecef", linewidth=0.8)
    ax.set_axisbelow(True)


def _rounds_chart(result: ScenarioResult, path: Path) -> Path:
    rounds = [r.round_no for r in result.rounds]
    applied = [r.applied for r in result.rounds]
    quarantined = [r.quarantined for r in result.rounds]
    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=120)
    ax.bar(rounds, applied, color=ACCENT, width=0.7, label="applied")
    ax.bar(
        rounds,
        quarantined,
        bottom=applied,
        color=WARN,
        width=0.7,
        label="quarantined (stock halted)",
    )
    n = len(rounds)
    top = max(a + q for a, q in zip(applied, quarantined, strict=True)) if rounds else 1
    for x, label in (
        (n // 4, "column added"),
        (n // 2, "crash, restart"),
        ((3 * n) // 4, "type change"),
    ):
        if x in rounds:
            ax.axvline(x, color=MUTED, linestyle="--", linewidth=1)
            ax.text(x + 0.15, top * 1.02, label, fontsize=8, color=INK)
    ax.set_ylim(0, top * 1.15)
    ax.set_xlabel("Streaming round (1,000 source transactions each)", color=INK, fontsize=9)
    ax.set_ylabel("Change events", color=INK, fontsize=9)
    ax.set_title(
        "Change events per round: nothing lost through a crash and a halt",
        color=INK,
        fontsize=11,
        loc="left",
    )
    ax.set_xticks(rounds)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def _dispensing_chart(result: ScenarioResult, path: Path) -> Path:
    warehouse = result.warehouse
    assert warehouse is not None
    marts.build(warehouse)
    rows = warehouse.query(
        "SELECT day, sum(items) FROM mart_daily_dispensing GROUP BY day ORDER BY day"
    )
    fig, ax = plt.subplots(figsize=(8, 3.2), dpi=120)
    days = [d for d, _ in rows]
    items = [float(v) for _, v in rows]
    rolling = [
        sum(items[max(0, i - 6) : i + 1]) / len(items[max(0, i - 6) : i + 1])
        for i in range(len(items))
    ]
    ax.plot(days, items, color=MUTED, linewidth=1.0, label="daily")
    ax.plot(days, rolling, color=ACCENT, linewidth=2.0, label="7-day average")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.set_ylabel("Items dispensed", color=INK, fontsize=9)
    ax.set_title(
        "Items dispensed per day across the chain (gold layer)", color=INK, fontsize=11, loc="left"
    )
    _style(ax)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path

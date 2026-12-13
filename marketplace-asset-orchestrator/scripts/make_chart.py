"""Runs the demo scenario with and without early cutoff and charts the steps executed."""

import sys
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from marketplace_asset_orchestrator.demo import format_comparison, run_scenario

OUT = Path(__file__).resolve().parent.parent / "docs" / "recompute_by_phase.png"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        cut = run_scenario(Path(tmp) / "cut", early_cutoff=True)
        nocut = run_scenario(Path(tmp) / "nocut", early_cutoff=False)
    print(format_comparison(cut, nocut))
    phases = [r.phase for r in cut][1:]  # the backfill is identical by construction
    ran_cut = [r.success for r in cut][1:]
    ran_nocut = [r.success for r in nocut][1:]
    fig, ax = plt.subplots(figsize=(8, 4))
    xs = range(len(phases))
    ax.bar([x - 0.2 for x in xs], ran_nocut, 0.4, label="without early cutoff", color="#b0b7c3")
    ax.bar([x + 0.2 for x in xs], ran_cut, 0.4, label="with early cutoff", color="#1f5f8b")
    for x, (a, b) in enumerate(zip(ran_nocut, ran_cut, strict=True)):
        ax.text(x - 0.2, a + 3, str(a), ha="center", fontsize=8)
        ax.text(x + 0.2, b + 3, str(b), ha="center", fontsize=8)
    ax.set_xticks(list(xs), phases)
    ax.set_ylabel("partitions recomputed")
    ax.set_title("Work done after each change (61-day history)", loc="left", fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT, dpi=120)
    return 0


if __name__ == "__main__":
    sys.exit(main())

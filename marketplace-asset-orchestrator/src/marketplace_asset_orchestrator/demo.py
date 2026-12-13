"""The end-to-end scenario behind the README numbers, run twice: with and without early cutoff.

1. Backfill: land 1 Oct to 29 Nov 2026 and materialise everything.
2. New day: land 30 Nov (Cyber Monday) and tick.
3. Correction: the orders system re-delivers 12 Nov with a seller's mis-keyed prices fixed; tick.
4. Code change: bump the commission logic's code version; tick.
5. No-op: tick again with nothing new; nothing should run.
"""

from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .engine.automation import tick
from .pipeline.sources import correct_price_glitch, generate
from .project import Project

PHASES = ("backfill", "new day", "late correction", "code change", "no-op tick")


@dataclass
class PhaseResult:
    phase: str
    planned: int
    success: int
    cutoff: int
    failed: int
    seconds: float


def _tick(project: Project, early_cutoff: bool, phase: str) -> PhaseResult:
    started = time.perf_counter()
    plan, result = tick(
        project.graph,
        project.catalog,
        project.default_as_of(),
        project.resources,
        lookback_days=90,
        executor_options={
            "max_workers": 4,
            "pools": {"warehouse": 1},
            "early_cutoff": early_cutoff,
        },
    )
    return PhaseResult(
        phase,
        len(plan),
        result.count("success"),
        result.count("cutoff"),
        result.count("failed") + result.count("check_failed"),
        time.perf_counter() - started,
    )


def run_scenario(root: Path, early_cutoff: bool, orders_per_day: int = 1800) -> list[PhaseResult]:
    if root.exists():
        shutil.rmtree(root)
    project = Project.open(root)
    results: list[PhaseResult] = []
    try:
        generate(project.landing, date(2026, 11, 29), orders_per_day=orders_per_day)
        results.append(_tick(project, early_cutoff, PHASES[0]))
        generate(project.landing, date(2026, 11, 30), orders_per_day=orders_per_day)
        results.append(_tick(project, early_cutoff, PHASES[1]))
        correct_price_glitch(project.landing)
        results.append(_tick(project, early_cutoff, PHASES[2]))
        project.graph["seller_daily_sales"].code_version = "2"
        results.append(_tick(project, early_cutoff, PHASES[3]))
        results.append(_tick(project, early_cutoff, PHASES[4]))
    finally:
        project.close()
    return results


def format_comparison(with_cutoff: list[PhaseResult], without: list[PhaseResult]) -> str:
    head = (
        f"{'phase':<17}{'planned':>9}{'ran':>7}{'cut off':>9}{'secs':>7}"
        f"   |{'planned':>9}{'ran':>7}{'secs':>7}"
    )
    lines = [f"{'':<17}{'with early cutoff':^32}   |{'without':^23}", head, "-" * len(head)]
    for a, b in zip(with_cutoff, without, strict=True):
        lines.append(
            f"{a.phase:<17}{a.planned:>9}{a.success:>7}{a.cutoff:>9}{a.seconds:>7.2f}"
            f"   |{b.planned:>9}{b.success:>7}{b.seconds:>7.2f}"
        )
    return "\n".join(lines)

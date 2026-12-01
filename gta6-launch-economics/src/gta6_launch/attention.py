"""The launch's effect on the internet: Wikipedia attention, comparison with earlier launches, and network load."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from gta6_launch.facts import v

DATA = Path(__file__).resolve().parents[2] / "data"
LAUNCH = pd.Timestamp("2026-11-19")
BASELINE = ("2026-10-01", "2026-10-31")  # a normal month, before pre-loads and launch coverage
LAUNCH_WINDOW = ("2026-11-17", "2026-11-30")


def load(name: str) -> pd.DataFrame:
    if name == "benchmarks":
        return pd.read_csv(DATA / "wiki_launch_benchmarks.csv")
    return pd.read_csv(DATA / f"{name}.csv", index_col="date", parse_dates=["date"])


@dataclass(frozen=True)
class Spike:
    baseline: float  # average daily views in October 2026
    peak: int
    peak_date: pd.Timestamp
    multiple: float  # peak / baseline
    excess: float  # views above baseline from 17 to 30 November
    half_life_days: float  # how fast extra attention fades after the peak
    latest_multiple: float  # last day / baseline


def spike(s: pd.Series) -> Spike:
    base = float(s.loc[BASELINE[0] : BASELINE[1]].mean())
    window = s.loc[LAUNCH_WINDOW[0] : LAUNCH_WINDOW[1]]
    peak_date = window.idxmax()
    return Spike(
        baseline=base,
        peak=int(window.max()),
        peak_date=peak_date,
        multiple=float(window.max() / base),
        excess=float((window - base).clip(lower=0).sum()),
        half_life_days=half_life(s.loc[peak_date:], base),
        latest_multiple=float(s.iloc[-1] / base),
    )


def half_life(after_peak: pd.Series, baseline: float) -> float:
    """Fit log(views above baseline) = a - k*t from the peak onwards; half-life = ln2 / k."""
    extra = (after_peak - baseline).to_numpy(dtype=float)
    keep = extra > 0
    if keep.sum() < 3:
        return float("nan")
    t = np.arange(len(extra))[keep]
    slope = np.polyfit(t, np.log(extra[keep]), 1)[0]
    return float(np.log(2) / -slope) if slope < 0 else float("inf")


def spikes(df: pd.DataFrame) -> pd.DataFrame:
    rows = {c: spike(df[c]).__dict__ for c in df.columns}
    return pd.DataFrame(rows).T


def language_table(df: pd.DataFrame) -> pd.DataFrame:
    sp = spikes(df)
    sp["share_of_launch_day"] = df.loc[LAUNCH] / df.loc[LAUNCH].sum()
    return sp.sort_values("multiple", ascending=False)


def benchmarks(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Each launch against its own quiet baseline (days -30 to -8), on English Wikipedia."""
    df = load("benchmarks") if df is None else df
    rows = []
    for game, g in df.groupby("game", sort=False):
        g = g.set_index("day")["views"]
        base = g.loc[-30:-8].mean()
        week = g.loc[0:6]
        rows.append(
            {
                "game": game,
                "launch": df.loc[df["game"] == game, "launch"].iloc[0],
                "baseline": base,
                "peak": int(g.loc[-1:3].max()),
                "multiple": g.loc[-1:3].max() / base,
                "launch_week_views": int(week.sum()),
                "day11_vs_peak": g.loc[11] / g.loc[-1:3].max(),
            }
        )
    return pd.DataFrame(rows).sort_values("launch_week_views", ascending=False).reset_index(drop=True)


def indexed(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Views by day from launch, divided by each game's own baseline (for the comparison chart)."""
    df = load("benchmarks") if df is None else df
    out = {}
    for game, g in df.groupby("game", sort=False):
        g = g.set_index("day")["views"]
        out[game] = g / g.loc[-30:-8].mean()
    return pd.DataFrame(out)


@dataclass(frozen=True)
class Network:
    preload_exabytes: float  # pre-release units x download size
    share_of_decix_2025: float  # that volume vs everything DE-CIX carried in 2025
    frankfurt_downloads_per_second: float
    hours_at_100mbps: float  # one download on a 100 Mbit/s line


def network() -> Network:
    size_bytes = v("game_size_gb") * 1e9
    eb = v("prerelease_units") * 1e6 * size_bytes / 1e18
    return Network(
        preload_exabytes=eb,
        share_of_decix_2025=eb / v("decix_2025_eb"),
        frankfurt_downloads_per_second=v("decix_fra_tbps") * 1e12 / 8 / size_bytes,
        hours_at_100mbps=size_bytes * 8 / 100e6 / 3600,
    )

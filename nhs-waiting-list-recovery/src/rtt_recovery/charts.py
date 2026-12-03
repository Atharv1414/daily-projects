"""Static charts for the README and briefing (PNG). The interactive versions are on the dashboard."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from rtt_recovery import analysis as A  # noqa: E402
from rtt_recovery import data as D  # noqa: E402
from rtt_recovery import model as M  # noqa: E402
from rtt_recovery import options as O  # noqa: E402

BLUE, ORANGE, GREEN, GOLD, PURPLE, RED, GREY, INK = (
    "#005eb8",
    "#e5701a",
    "#12936b",
    "#b58300",
    "#8a4fbf",
    "#c9373b",
    "#b8c0ca",
    "#0d1b2a",
)
plt.rcParams.update(
    {
        "font.size": 10.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": "#e3e6ea",
        "grid.linewidth": 0.8,
        "axes.edgecolor": "#b8c0ca",
        "axes.titleweight": "bold",
        "axes.titlesize": 12.5,
        "axes.titlelocation": "left",
        "text.parse_math": False,
        "figure.dpi": 110,
    }
)


def _dates(months) -> pd.DatetimeIndex:
    return pd.to_datetime([f"{m}-15" for m in months])


def _pct(ax, axis="y", decimals=0):
    fmt = matplotlib.ticker.PercentFormatter(1.0, decimals=decimals)
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def _save(fig, path: Path):
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def trend(path: Path):
    n = D.national()
    base = M.run()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(_dates(n.index), n["pct_18"], color=BLUE, lw=2.5, marker="o", ms=3, label="Actual")
    ax.plot(
        _dates([D.latest(), *base.months]),
        [n["pct_18"].iloc[-1], *base.pct_18],
        color=GREY,
        lw=2,
        ls=":",
        label="Forecast if nothing changes",
    )
    for y, lab, c in ((0.65, "65% interim target (Mar 2026)", GREEN), (0.70, "70% target (Mar 2027)", ORANGE)):
        ax.axhline(y, color=c, ls="--", lw=1.3, label=lab)
    ax.axvspan(pd.Timestamp("2026-04-01"), pd.Timestamp("2027-03-31"), color=ORANGE, alpha=0.06)
    ax.set_ylim(0.56, 0.735)
    _pct(ax)
    ax.set_title("Share of patients waiting under 18 weeks, England")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _save(fig, path)


def flows(path: Path):
    n = D.national().iloc[1:]
    x = _dates(n.index)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    w = 20
    ax.bar(x, n["new_periods"], width=w, color=BLUE, label="New referrals")
    ax.bar(x, -n["stops_non_admitted"], width=w, color=GREEN, label="Treated: outpatient")
    ax.bar(x, -n["stops_admitted"], width=w, bottom=-n["stops_non_admitted"], color=PURPLE, label="Treated: admitted")
    ax.bar(x, -n["other_removals"], width=w, bottom=-n["stops"], color=GOLD, label="Other removals (validation)")
    ax.axhline(0, color=INK, lw=0.8)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1e6:.1f}m"))
    ax.set_title("What joins and leaves the list each month")
    ax.legend(loc="lower left", ncol=4, frameon=False, fontsize=8.5, bbox_to_anchor=(0, -0.22))
    _save(fig, path)


def specialty_gap(path: Path):
    s = A.specialties().head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    ax.barh(s["name"], s["gap_to_70"], color=ORANGE)
    for i, (g, p) in enumerate(zip(s["gap_to_70"], s["pct_18"], strict=True)):
        ax.text(g, i, f"  {p:.1%}", va="center", fontsize=9, color=INK)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Gap to 70% by specialty (patients to move under 18 weeks)")
    ax.grid(axis="y", visible=False)
    _save(fig, path)


def status_and_pareto(path: Path):
    t = A.trust_targets()
    nhs = t[t["type"] == "NHS trust"]
    counts = A.status_counts(t)
    par = A.pareto(nhs)
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1, 1.2]})
    order = ["Met", "On track", "Behind", "Going backwards"]
    vals = [counts.get(k, 0) for k in order]
    a.barh(order, vals, color=[GREEN, GREEN, GOLD, RED])
    a.invert_yaxis()
    for i, v in enumerate(vals):
        a.text(v, i, f" {v}", va="center")
    a.set_title("NHS trusts vs March 2027 target")
    a.grid(axis="y", visible=False)
    a.set_xlim(0, max(vals) * 1.2)
    cum = par["curve"]
    b.plot(range(1, len(cum) + 1), cum, color=BLUE, lw=2.5)
    b.axhline(0.5, color=GREY, ls="--", lw=1)
    b.scatter([par["trusts_for_half"]], [0.5], color=ORANGE, zorder=3)
    b.annotate(
        f"{par['trusts_for_half']} trusts hold half the gap",
        (par["trusts_for_half"], 0.5),
        xytext=(12, -16),
        textcoords="offset points",
        fontsize=9.5,
    )
    _pct(b)
    b.set_xlabel("NHS trusts, largest gap first")
    b.set_title("Share of the gap held by the top trusts")
    _save(fig, path)


def options(path: Path):
    ops = [o for o in O.appraise() if not o.key.startswith("_")]
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    for o in ops:
        c = GREEN if o.pct_mar27 >= 0.70 else GREY
        ax.scatter(o.cost_gbp / 1e6, o.pct_mar27, s=110, color=c, zorder=3)
        ax.annotate(o.name, (o.cost_gbp / 1e6, o.pct_mar27), xytext=(8, 6), textcoords="offset points", fontsize=9.5)
    ax.axhline(0.70, color=ORANGE, ls="--", lw=1.3)
    ax.text(0, 0.7008, "70% target", color=ORANGE, fontsize=9)
    _pct(ax, decimals=1)
    ax.set_xlabel("Estimated cost to March 2027 (GBP m, base case)")
    ax.set_title("Options: 18-week share in March 2027 against cost")
    ax.set_xlim(-30, max(o.cost_gbp for o in ops) / 1e6 * 1.35)
    _save(fig, path)


def backtest(path: Path):
    n = D.national()
    fig, ax = plt.subplots(figsize=(9, 3.9))
    ax.plot(_dates(n.index), n["pct_18"], color=INK, lw=2, label="Actual")
    colors = [BLUE, PURPLE, ORANGE, GREEN]
    for c, start in zip(colors, ("2025-06", "2025-09", "2025-12", "2026-03"), strict=True):
        b = M.backtest(start)
        ax.plot(
            _dates([start, *b.months]),
            [n.loc[start, "pct_18"], *b.predicted],
            color=c,
            ls=":",
            lw=2,
            label=f"Model from {start} (error {b.mae_pp:.1f} pts)",
        )
    _pct(ax)
    ax.set_ylim(0.56, 0.70)
    ax.set_title("Back-tests: the model against what happened")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    _save(fig, path)


def spotlight(path: Path):
    fig, ax = plt.subplots(figsize=(9, 3.9))
    for (code, name), c in zip(D.SPOTLIGHT.items(), (BLUE, ORANGE, GREEN), strict=True):
        tr = A.specialty_trend(code)
        ax.plot(_dates(tr.index), tr["pct_18"], color=c, lw=2.2, label=name)
    ax.axhline(0.70, color=GREY, ls="--", lw=1)
    _pct(ax)
    ax.set_title("Neurology, dermatology and rheumatology: share under 18 weeks")
    ax.legend(frameon=False, fontsize=9)
    _save(fig, path)


def build_all(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    jobs = {
        "1_trend.png": trend,
        "2_flows.png": flows,
        "3_specialty_gap.png": specialty_gap,
        "4_trusts.png": status_and_pareto,
        "5_options.png": options,
        "6_backtest.png": backtest,
        "7_spotlight.png": spotlight,
    }
    paths = []
    for name, fn in jobs.items():
        fn(out / name)
        paths.append(out / name)
    return paths

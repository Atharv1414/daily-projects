"""Static charts for the README (light mode). Thin marks, direct labels, one axis per chart, recessive grid."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

from gta6_launch import attention as A  # noqa: E402
from gta6_launch import forecast as FC  # noqa: E402
from gta6_launch import market as K  # noqa: E402
from gta6_launch import money as M  # noqa: E402
from gta6_launch import sensitivity  # noqa: E402
from gta6_launch.facts import v  # noqa: E402

# Validated categorical slots (light mode) and neutrals.
BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
SURFACE, INK, INK2, MUTED, GRID, NEUTRAL = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c9c8c2"

plt.rcParams.update(
    {
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "axes.titlesize": 12,
        "axes.titlelocation": "left",
        "axes.titlecolor": INK,
        "text.parse_math": False,  # so "$" is a dollar sign, not maths
    }
)


def _grid(ax, axis: str = "y") -> None:
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def _titles(fig, title: str, subtitle: str) -> None:
    fig.text(0.012, 0.975, title, fontsize=12, fontweight="bold", color=INK, va="top", ha="left")
    fig.text(0.012, 0.915, subtitle, fontsize=9, color=INK2, va="top", ha="left")


def _save(fig, path: Path) -> Path:
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def _money_split(s: M.Split, out: Path) -> Path:
    parts = s.parts()
    labels = list(parts)[::-1]
    vals = [parts[k] for k in labels]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    colors = [BLUE if k.startswith("Take-Two") else NEUTRAL for k in labels]
    bars = ax.barh(labels, vals, color=colors, height=0.55)
    for b, val in zip(bars, vals, strict=True):
        ax.text(
            b.get_width() + 25,
            b.get_y() + b.get_height() / 2,
            f"${val / 1000:.2f}bn  ({val / s.retail:.0%})",
            va="center",
            color=INK,
            fontsize=9,
        )
    ax.set_xlim(0, max(vals) * 1.35)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x / 1000:.1f}bn"))
    _grid(ax, "x")
    _titles(
        fig,
        f"Take-Two kept about ${s.take_two / 1000:.1f}bn of the $3.79bn spent on day one",
        "Base case split of day-one retail sales. Retail total: Take-Two (grade A); split: assumptions",
    )
    return _save(fig, out / "1_money_split.png")


def who_earned(out: Path) -> Path:
    lo, base, hi = (M.summary(n) for n in ("low", "base", "high"))
    rows = [
        ("Take-Two, day one", "take_two"),
        ("Sony & Microsoft store fees, day one", "store_fees"),
        ("Advertising value of the streams to Take-Two", "media_value"),
        ("Streamers, launch week", "creators_total"),
        ("Twitch, YouTube & Kick, launch week", "platforms_total"),
        ("TheBurntPeanut, launch week", "top_streamer"),
    ][::-1]
    fig, ax = plt.subplots(figsize=(8.4, 3.8))
    for i, (_label, k) in enumerate(rows):
        a, b, c = sorted([lo[k], base[k], hi[k]])
        color = BLUE if k == "take_two" else (ORANGE if k in ("creators_total", "top_streamer") else MUTED)
        ax.plot([a, c], [i, i], color=color, linewidth=2, solid_capstyle="round", alpha=0.45)
        ax.plot([base[k]], [i], "o", color=color, markersize=8, markeredgecolor=SURFACE, markeredgewidth=2)
        ax.text(
            c * 1.25,
            i,
            f"${base[k]:,.1f}m" if base[k] < 100 else f"${base[k] / 1000:.2f}bn",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.set_xscale("log")
    ax.set_xlim(0.1, 12_000)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x:,.0f}m" if x >= 1 else f"${x:.1f}m"))
    _grid(ax, "x")
    _titles(
        fig,
        "Streamers made 0.7 cents for each dollar Take-Two made on day one",
        "Dot = base case, line = low to high case. Log scale: each gridline is 10x the last",
    )
    return _save(fig, out / "2_who_earned.png")


def attention_lines(out: Path) -> Path:
    df = A.load("wiki_en_articles")
    base = df.loc[A.BASELINE[0] : A.BASELINE[1]].mean()
    idx = (df / base).loc["2026-10-15":]
    names = {
        "Grand_Theft_Auto_VI": ("GTA VI", BLUE),
        "Rockstar_Games": ("Rockstar Games", ORANGE),
        "Take-Two_Interactive": ("Take-Two", AQUA),
        "Grand_Theft_Auto_V": ("GTA V", YELLOW),
    }
    fig, ax = plt.subplots(figsize=(8.4, 4))
    # Direct labels left of each peak (empty space before the launch), at least 4 units apart.
    peaks = sorted(((idx[c].max(), c) for c in names), reverse=True)
    label_y, last = {}, None
    for y, c in peaks:
        label_y[c] = y if last is None else min(y, last - 4)
        last = label_y[c]
    for col, (label, color) in names.items():
        ax.plot(idx.index, idx[col], color=color, linewidth=2, label=label)
        ax.text(
            idx[col].idxmax() - pd.Timedelta(days=1.7),
            label_y[col],
            f"{label} {idx[col].max():.0f}x",
            color=INK,
            fontsize=9,
            va="center",
            ha="right",
        )
    ax.axhline(1, color=MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(idx.index[0], 2.2, "October average = 1", color=INK2, fontsize=8)
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    _grid(ax)
    ax.set_ylabel("Daily views / October average")
    _titles(
        fig,
        "Launch day sent GTA VI's Wikipedia page to 46x its normal traffic",
        "English Wikipedia daily views (people, not bots), indexed to each page's October 2026 average",
    )
    return _save(fig, out / "3_wikipedia_attention.png")


def launch_comparison(out: Path) -> Path:
    b = A.benchmarks().sort_values("launch_week_views")
    fig, ax = plt.subplots(figsize=(8, 3.8))
    colors = [BLUE if g == "Grand Theft Auto VI" else NEUTRAL for g in b["game"]]
    labels = [f"{g} ({str(d)[:4]})" for g, d in zip(b["game"], b["launch"], strict=True)]
    bars = ax.barh(labels, b["launch_week_views"] / 1e6, color=colors, height=0.6)
    for bar, d11 in zip(bars, b["day11_vs_peak"], strict=True):
        ax.text(
            bar.get_width() + 0.03,
            bar.get_y() + bar.get_height() / 2,
            f"{bar.get_width():.2f}m   day 11 at {d11:.0%} of peak",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_xlim(0, b["launch_week_views"].max() / 1e6 * 1.55)
    ax.set_xlabel("English Wikipedia views in launch week (millions)")
    _grid(ax, "x")
    _titles(
        fig,
        "Biggest launch week on Wikipedia of any recent game, and the fastest fade",
        "Views on days 0-6 after release; 'day 11' shows how much of the peak was still there",
    )
    return _save(fig, out / "4_launch_comparison.png")


def languages(out: Path) -> Path:
    t = A.language_table(A.load("wiki_gta6_languages")).sort_values("multiple")
    names = {
        "en": "English",
        "es": "Spanish",
        "de": "German",
        "fr": "French",
        "pt": "Portuguese",
        "it": "Italian",
        "pl": "Polish",
        "ru": "Russian",
        "ja": "Japanese",
        "zh": "Chinese",
    }
    fig, ax = plt.subplots(figsize=(8, 3.8))
    bars = ax.barh([names[c] for c in t.index], t["multiple"], color=BLUE, height=0.6)
    for bar, peak in zip(bars, t["peak"], strict=True):
        ax.text(
            bar.get_width() + 0.8,
            bar.get_y() + bar.get_height() / 2,
            f"{bar.get_width():.0f}x  ({peak:,} views)",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_xlim(0, t["multiple"].max() * 1.35)
    ax.set_xlabel("Launch-day peak / October daily average")
    _grid(ax, "x")
    _titles(
        fig,
        "The spike was global: every language edition jumped 24x or more",
        "GTA VI article on ten Wikipedia language editions",
    )
    return _save(fig, out / "5_languages.png")


def event_study(out: Path) -> Path:
    _, table, ar = K.study()
    t_results = table.loc[table["window"] == "[+0, +0]", "t"].iloc[0]
    t_launch = table.loc[table["window"] == "[+0, +6]", "t"].iloc[0]
    r = K.returns()
    win = slice("2026-11-03", None)
    start = pd.Series([0.0], index=[pd.Timestamp("2026-11-02")])  # cumulative from the 2 Nov close
    car = pd.concat([start, ar.loc[win].cumsum()])
    adj = pd.concat([start, (r[K.STOCK] - r[K.MARKET]).loc[win].cumsum()])
    fig, ax = plt.subplots(figsize=(8.4, 3.9))
    ax.plot(car.index, car * 100, color=BLUE, linewidth=2, label="Market model")
    ax.plot(adj.index, adj * 100, color=ORANGE, linewidth=2, label="Market-adjusted (beta = 1)")
    ax.text(
        car.index[-1] + pd.Timedelta(days=0.4),
        car.iloc[-1] * 100,
        f"{car.iloc[-1]:+.0%}",
        fontsize=9,
        va="center",
        color=INK,
    )
    ax.text(
        adj.index[-1] + pd.Timedelta(days=0.4),
        adj.iloc[-1] * 100,
        f"{adj.iloc[-1]:+.0%}",
        fontsize=9,
        va="center",
        color=INK,
    )
    for day, label in (("2026-11-10", "Results +\npre-orders"), ("2026-11-19", "Launch")):
        d = pd.Timestamp(day)
        ax.axvline(d, color=MUTED, linewidth=1, linestyle=(0, (3, 3)))
        ax.text(
            d + pd.Timedelta(days=0.3),
            ax.get_ylim()[1] * 0.92 if ax.get_ylim()[1] > 0 else 1,
            label,
            fontsize=8,
            color=INK2,
            va="top",
        )
    ax.axhline(0, color=GRID, linewidth=1)
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.set_xlim(car.index[0], car.index[-1] + pd.Timedelta(days=2.5))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:+.0f}%"))
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    _grid(ax)
    ax.set_ylabel("Cumulative return beyond the market")
    _titles(
        fig,
        "Take-Two beat the market by over 20% in November; results day stands out most",
        f"Take-Two (TTWO) return beyond the Nasdaq-100 (QQQ), cumulative from the 2 Nov close. "
        f"Results day: t = {t_results:.1f}; launch week: t = {t_launch:.1f}",
    )
    return _save(fig, out / "6_share_price.png")


def reconciliation(out: Path) -> Path:
    qs = {n: FC.quarter(n) for n in ("low", "base", "high")}
    cats = ["Outlook\n(9 Nov)"] + [f"Forecast\n{n}" for n in qs]
    fig, ax = plt.subplots(figsize=(8.4, 4.2))
    ax.axhspan(v("q3_guide_low"), v("q3_guide_high"), color=MUTED, alpha=0.18, linewidth=0)
    ax.bar(cats[0], v("q3_guide_high"), color=MUTED, width=0.55)
    bottoms = [0.0] * 3
    for label, key, color in (
        ("Rest of Take-Two", "rest_of_take_two", NEUTRAL),
        ("GTA VI day one", "day_one", BLUE),
        ("GTA VI 20 Nov-31 Dec", "tail", AQUA),
    ):
        vals = [getattr(q, key) for q in qs.values()]
        ax.bar(cats[1:], vals, bottom=bottoms, color=color, width=0.55, label=label, edgecolor=SURFACE, linewidth=1.5)
        bottoms = [b + x for b, x in zip(bottoms, vals, strict=True)]
    ax.text(0, v("q3_guide_high") + 120, "$3.35-3.50bn", ha="center", fontsize=9, color=INK)
    for i, q in enumerate(qs.values(), start=1):
        ax.text(
            i, q.total + 120, f"${q.total / 1000:.2f}bn ({q.vs_guide_high:+.0%})", ha="center", fontsize=9, color=INK
        )
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x / 1000:.0f}bn"))
    ax.set_ylim(0, max(q.total for q in qs.values()) * 1.15)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    _grid(ax)
    _titles(
        fig,
        "Public figures imply a quarter far above Take-Two's own outlook",
        "Net Bookings, Oct-Dec 2026. Shaded band: the outlook range. A gap this size is a question to test, "
        "not a forecast to bet on",
    )
    return _save(fig, out / "7_reconciliation.png")


def tornado(out: Path) -> Path:
    labels = {
        "tax_share": "Sales tax / VAT share",
        "platform_fee": "Store fee",
        "physical_keep": "Boxed-copy share",
        "digital_share": "Digital share",
        "rate_twitch": "Twitch $ per hour",
        "rate_kick": "Kick $ per hour",
        "rate_youtube": "YouTube $ per hour",
    }
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.6))
    for ax, key, unit, title in (
        (axes[0], "take_two", 1000, "Take-Two's day one ($bn)"),
        (axes[1], "creators", 1, "Streamers' launch week ($m)"),
    ):
        t = sensitivity.tornado(key).iloc[::-1]
        base = t["base"].iloc[0]
        y = [labels[a] for a in t["assumption"]]
        ax.barh(y, (t["at_low"] - base) / unit, left=base / unit, color=NEUTRAL, height=0.5, label="At low")
        ax.barh(y, (t["at_high"] - base) / unit, left=base / unit, color=BLUE, height=0.5, label="At high")
        ax.axvline(base / unit, color=MUTED, linewidth=1)
        ax.set_title(title, fontsize=10, loc="left", color=INK2, fontweight="normal")
        _grid(ax, "x")
    axes[0].xaxis.set_major_locator(MaxNLocator(4))
    axes[0].xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x:.2f}bn"))
    axes[1].xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x:.0f}m"))
    axes[1].legend(frameon=False, fontsize=9, loc="lower right")
    _titles(
        fig,
        "Take-Two's share is robust; streamer income hangs on one number",
        "Each assumption moved to its low and high value, everything else at base",
    )
    return _save(fig, out / "8_sensitivity.png")


def build_all(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    return [
        _money_split(M.split(M.scenario("base")), out),
        who_earned(out),
        attention_lines(out),
        launch_comparison(out),
        languages(out),
        event_study(out),
        reconciliation(out),
        tornado(out),
    ]

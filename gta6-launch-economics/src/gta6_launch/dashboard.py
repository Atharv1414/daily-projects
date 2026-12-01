"""Build the interactive dashboard: one self-contained HTML page (site/index.html), ready for GitHub Pages.

All numbers come from the Python models and are embedded as JSON. The scenario controls recompute the revenue split
and streamer income in the browser with web/model.js, which is tested against money.py (tests/test_dashboard.py).
"""

from __future__ import annotations

import json
from datetime import date
from importlib import resources
from pathlib import Path

import pandas as pd

from gta6_launch import attention as A
from gta6_launch import forecast as FC
from gta6_launch import market as K
from gta6_launch import money as M
from gta6_launch import quality, report, sensitivity
from gta6_launch.assumptions import ASSUMPTIONS, CREATOR_SHARE
from gta6_launch.facts import FACTS, v

DATA_DATE = date(2026, 12, 1)  # data runs to 30 November 2026
REPO = "https://github.com/Atharv1414/daily-projects/tree/main/gta6-launch-economics"
BRIEFING = "https://github.com/Atharv1414/daily-projects/blob/main/gta6-launch-economics/docs/BRIEFING.md"
XLSX = "https://github.com/Atharv1414/daily-projects/raw/main/gta6-launch-economics/reports/gta6_launch_economics.xlsx"
LIVE = "https://atharv1414.github.io/gta6-launch-economics/"
LANG_NAMES = {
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
LABELS = {
    "tax_share": "Sales tax / VAT",
    "digital_share": "Digital share",
    "platform_fee": "Store fee",
    "physical_keep": "Boxed-copy share",
    "rate_twitch": "Twitch $/hour",
    "rate_youtube": "YouTube $/hour",
    "rate_kick": "Kick $/hour",
}


def asset(name: str) -> str:
    return resources.files("gta6_launch").joinpath("web", name).read_text(encoding="utf-8")


def _recon() -> tuple[list[dict], str]:
    rows = []
    for name in ("low", "base", "high"):
        q = FC.quarter(name)
        rows.append(
            {
                "scenario": name,
                "rest": q.rest_of_take_two,
                "day_one": q.day_one,
                "tail": q.tail,
                "total": q.total,
                "vs_guide_high": q.vs_guide_high,
            }
        )
    base = rows[1]
    lo, hi = rows[0], rows[2]
    text = (
        f"<p>Built from public figures, October-December Net Bookings come out at <b>{report.bn(base['total'])}</b> "
        f"(range {report.bn(lo['total'])} to {report.bn(hi['total'])}), <b>{base['vs_guide_high']:.0%} above</b> the "
        f"top of Take-Two's outlook. Day one alone is more than the GTA VI share the outlook implies.</p>"
        "<p>A gap this large is unusual for a company that knew its pre-orders, so it is treated as a question to "
        "test, not a prediction to bet on. The three explanations, most likely first:</p><ol>"
        "<li><b>What the $3.79bn counts.</b> It is the company's estimate of consumer spending. Copies sold in "
        "console bundles or at discount may be valued at full retail, while Take-Two books a lower wholesale "
        "price.</li>"
        "<li><b>A conservative outlook.</b> Set ten days before launch; Take-Two has a record of guiding cautiously "
        "around big releases.</li>"
        "<li><b>Timing.</b> If some pre-orders were booked before October the quarter would be smaller, but July-"
        "September bookings fell 18%, which argues against it.</li></ol>"
        "<div class='callout'>What settles it: Take-Two's October-December results in early February 2027. "
        "The model will be re-run against them.</div>"
    )
    return rows, text


def _who() -> list[dict]:
    lo, base, hi = (M.summary(n) for n in ("low", "base", "high"))
    rows = [
        ("Take-Two, day one", "Take-Two", "take_two", "blue"),
        ("Sony & Microsoft store fees, day one", "Store fees", "store_fees", "grey"),
        ("Advertising value of the streams", "Ad value", "media_value", "grey"),
        ("Streamers, launch week", "Streamers", "creators_total", "orange"),
        ("Twitch, YouTube & Kick, launch week", "Platforms", "platforms_total", "grey"),
        ("TheBurntPeanut, launch week", "Top streamer", "top_streamer", "orange"),
    ]
    out = []
    for label, short, k, color in rows:
        a, b = sorted([lo[k], hi[k]])
        out.append({"label": label, "short": short, "low": a, "base": base[k], "high": b, "color": color})
    return out


def _attention() -> dict:
    df = A.load("wiki_en_articles")
    base = df.loc[A.BASELINE[0] : A.BASELINE[1]].mean()
    win = df.loc["2026-10-15":]
    names = {
        "Grand_Theft_Auto_VI": "GTA VI",
        "Rockstar_Games": "Rockstar Games",
        "Take-Two_Interactive": "Take-Two",
        "Grand_Theft_Auto_V": "GTA V",
    }
    return {
        "dates": [d.strftime("%Y-%m-%d") for d in win.index],
        "peakDate": "2026-11-17",
        "series": [
            {"name": n, "values": [round(x, 3) for x in (win[c] / base[c])], "raw": [int(x) for x in win[c]]}
            for c, n in names.items()
        ],
    }


def _car() -> dict:
    _, events, ar = K.study()
    r = K.returns()
    win = slice("2026-11-03", None)
    car = pd.concat([pd.Series([0.0], index=[pd.Timestamp("2026-11-02")]), ar.loc[win].cumsum()])
    adj = pd.concat(
        [pd.Series([0.0], index=[pd.Timestamp("2026-11-02")]), (r[K.STOCK] - r[K.MARKET]).loc[win].cumsum()]
    )
    return {
        "dates": [d.strftime("%Y-%m-%d") for d in car.index],
        "model": [round(x, 5) for x in car],
        "adjusted": [round(x, 5) for x in adj],
        "events": [{"date": "2026-11-10", "label": "Results + pre-orders"}, {"date": "2026-11-19", "label": "Launch"}],
    }


def data() -> dict:
    k = report.key_numbers()
    net = A.network()
    recon, recon_text = _recon()
    _, events, _ = K.study()
    checks = quality.frame()
    bench = A.benchmarks()
    langs = A.language_table(A.load("wiki_gta6_languages"))
    return {
        "facts": {key: f.value for key, f in FACTS.items()},
        "assumptions": {key: {"low": a.low, "base": a.base, "high": a.high} for key, a in ASSUMPTIONS.items()},
        "streamCtx": {"hours": M.platform_hours(), "creatorShare": CREATOR_SHARE},
        "baselineRange": {
            "low": min(ASSUMPTIONS["baseline_ex_gta6"].low, ASSUMPTIONS["baseline_ex_gta6"].high),
            "high": max(ASSUMPTIONS["baseline_ex_gta6"].low, ASSUMPTIONS["baseline_ex_gta6"].high),
        },
        "kpis": {key: float(val) for key, val in k.items()},
        "recon": recon,
        "reconText": recon_text,
        "who": _who(),
        "attention": _attention(),
        "launches": [
            {
                "game": r.game,
                "launch": str(r.launch),
                "launch_week_views": int(r.launch_week_views),
                "multiple": float(r.multiple),
                "day11_vs_peak": float(r.day11_vs_peak),
            }
            for r in bench.itertuples()
        ],
        "languages": [
            {"name": LANG_NAMES[c], "multiple": float(r.multiple), "peak": int(r.peak)} for c, r in langs.iterrows()
        ],
        "network": [
            ("DE-CIX global peak", f"{v('decix_global_tbps')} Tbit/s"),
            ("Frankfurt record", f"{v('decix_fra_tbps')} Tbit/s (+{v('decix_fra_uplift'):.0%})"),
            ("Full downloads per second", f"{net.frankfurt_downloads_per_second:.0f}"),
            ("Pre-load volume", f"{net.preload_exabytes:.1f} EB"),
            ("One download at 100 Mbit/s", f"{net.hours_at_100mbps:.1f} hours"),
            ("PSN outage reports", f"{v('psn_reports'):,.0f}+"),
        ],
        "car": _car(),
        "events": [
            {
                "event": "Results + pre-orders" if r.event.startswith("Q2") else "Launch",
                "window": r.window,
                "car": float(r.car),
                "t": float(r.t),
                "car_adj": float(r.car_market_adjusted),
                "t_adj": float(r.t_market_adjusted),
            }
            for r in events.itertuples()
        ],
        "tornado": {
            out: [
                {
                    "label": LABELS.get(r.assumption, r.assumption),
                    "at_low": float(r.at_low),
                    "at_high": float(r.at_high),
                    "base": float(r.base),
                }
                for r in sensitivity.tornado(out).itertuples()
            ]
            for out in ("take_two", "creators")
        },
        "sources": [
            {
                "what": f.what,
                "value": (f"{f.value:,.0f}" if f.value >= 100 else f"{f.value:g}") + f" {f.unit}",
                "grade": f.grade,
                "source": f.source,
                "url": f.url,
            }
            for f in FACTS.values()
        ],
        "quality": {
            "passed": int(checks["passed"].sum()),
            "total": len(checks),
            "failed": int((~checks["passed"]).sum()),
        },
    }


def _stable(x):
    """Round floats to 8 significant digits so the page is identical on every platform."""
    if isinstance(x, float):
        return float(f"{x:.8g}")
    if isinstance(x, dict):
        return {k: _stable(v_) for k, v_ in x.items()}
    if isinstance(x, list | tuple):
        return [_stable(v_) for v_ in x]
    return x


def build(path: Path, repo: str = REPO, generated: date | None = None) -> Path:
    page = asset("template.html")
    payload = json.dumps(_stable(data()), separators=(",", ":")).replace("</", "<\\/")
    for marker, value in (
        ("/*__MODEL__*/", asset("model.js")),
        ("__DATA__", payload),
        ("__REPO__", repo),
        ("__BRIEFING__", BRIEFING),
        ("__XLSX__", XLSX),
        ("__LIVE__", LIVE),
        ("__GENERATED__", f"{(generated or DATA_DATE).day} {(generated or DATA_DATE):%B %Y}"),
    ):
        page = page.replace(marker, value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path

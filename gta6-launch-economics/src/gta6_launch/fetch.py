"""Download the public data this project uses and save it as CSV in data/.

Two free sources, no keys needed:

* Wikimedia pageviews API: daily human (``agent=user``) views of Wikipedia articles.
* Yahoo Finance chart API: daily closing prices for Take-Two (TTWO) and benchmarks.

The CSVs are committed, so the analysis and tests run offline. Run ``gta6-launch fetch`` to refresh them.
"""

from __future__ import annotations

import json
import ssl
import time
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

UA = "daily-projects-research/1.0 (portfolio analysis; https://github.com/Atharv1414/daily-projects)"
PAGEVIEWS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/{project}/all-access/user/{title}/daily/{start}/{end}"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={p1}&period2={p2}&interval=1d"

LAUNCH = date(2026, 11, 19)
WINDOW = (date(2026, 8, 1), date(2026, 11, 30))

# English Wikipedia articles: the game and the pages around it.
EN_ARTICLES = ["Grand_Theft_Auto_VI", "Grand_Theft_Auto_V", "Rockstar_Games", "Take-Two_Interactive"]

# The same GTA VI article in other languages (titles from Wikidata Q23648408).
LANGUAGES = {
    "en": "Grand_Theft_Auto_VI",
    "es": "Grand_Theft_Auto_VI",
    "de": "Grand_Theft_Auto_VI",
    "fr": "Grand_Theft_Auto_VI",
    "pt": "Grand_Theft_Auto_VI",
    "it": "Grand_Theft_Auto_VI",
    "pl": "Grand_Theft_Auto_VI",
    "ru": "Grand_Theft_Auto_VI",
    "ja": "グランド・セフト・オートVI",
    "zh": "俠盜獵車手VI",
}

# Earlier big launches on English Wikipedia, for comparison: article title(s) and release date.
# Baldur's Gate 3's article was renamed during its launch window, so views are split across two titles; add them.
BENCHMARKS = {
    "Red Dead Redemption 2": (("Red_Dead_Redemption_2",), date(2018, 10, 26)),
    "Cyberpunk 2077": (("Cyberpunk_2077",), date(2020, 12, 10)),
    "Elden Ring": (("Elden_Ring",), date(2022, 2, 25)),
    "Hogwarts Legacy": (("Hogwarts_Legacy",), date(2023, 2, 10)),
    "Baldur's Gate 3": (("Baldur's_Gate_3", "Baldur's_Gate_III"), date(2023, 8, 3)),
    "Black Myth: Wukong": (("Black_Myth:_Wukong",), date(2024, 8, 20)),
    "Grand Theft Auto VI": (("Grand_Theft_Auto_VI",), LAUNCH),
}
BENCH_DAYS = (-30, 11)  # GTA VI has only 11 days of data after launch so far

# EA would be the natural peer, but it stopped trading in August 2026 (taken private).
SYMBOLS = {"TTWO": "Take-Two Interactive", "QQQ": "Nasdaq-100 ETF (market)", "SONY": "Sony Group"}
PRICE_WINDOW = (date(2026, 3, 2), date(2026, 11, 30))


def _ssl_context() -> ssl.SSLContext:
    try:  # python.org builds on macOS ship without CA certificates
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30, context=_ssl_context()) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def pageviews(project: str, title: str, start: date, end: date) -> pd.Series:
    url = PAGEVIEWS.format(
        project=project,
        title=urllib.parse.quote(title, safe=""),
        start=start.strftime("%Y%m%d"),
        end=end.strftime("%Y%m%d"),
    )
    items = _get(url)["items"]
    s = pd.Series({pd.Timestamp(i["timestamp"][:8]): i["views"] for i in items}, dtype="int64")
    # Days with no views are missing from the API; they are real zeros.
    return s.reindex(pd.date_range(start, end, freq="D"), fill_value=0)


def prices(symbol: str, start: date, end: date) -> pd.Series:
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp())
    p2 = int(datetime(end.year, end.month, end.day, 23, 59, tzinfo=UTC).timestamp())
    res = _get(CHART.format(symbol=symbol, p1=p1, p2=p2))["chart"]["result"][0]
    ts = pd.to_datetime(res["timestamp"], unit="s").normalize()
    close = res["indicators"]["adjclose"][0]["adjclose"] if "adjclose" in res["indicators"] else None
    close = close or res["indicators"]["quote"][0]["close"]
    return pd.Series(close, index=ts, name=symbol, dtype="float64").dropna()


def fetch_all(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []

    en = pd.DataFrame({a: pageviews("en.wikipedia", a, *WINDOW) for a in EN_ARTICLES})
    en.index.name = "date"
    written.append(_save(en, out / "wiki_en_articles.csv"))

    lang = pd.DataFrame({code: pageviews(f"{code}.wikipedia", t, *WINDOW) for code, t in LANGUAGES.items()})
    lang.index.name = "date"
    written.append(_save(lang, out / "wiki_gta6_languages.csv"))

    rows = []
    for game, (titles, launch) in BENCHMARKS.items():
        start = launch + timedelta(days=BENCH_DAYS[0])
        end = launch + timedelta(days=BENCH_DAYS[1])
        s = sum(pageviews("en.wikipedia", t, start, end) for t in titles)
        for d, v in s.items():
            rows.append(
                {
                    "game": game,
                    "launch": launch.isoformat(),
                    "date": d.date().isoformat(),
                    "day": (d.date() - launch).days,
                    "views": int(v),
                }
            )
    written.append(_save(pd.DataFrame(rows), out / "wiki_launch_benchmarks.csv", index=False))

    px = pd.DataFrame({s: prices(s, *PRICE_WINDOW) for s in SYMBOLS}).dropna()
    px.index.name = "date"
    written.append(_save(px.round(4), out / "prices.csv"))
    return written


def _save(df: pd.DataFrame, path: Path, index: bool = True) -> Path:
    df.to_csv(path, index=index, date_format="%Y-%m-%d")
    return path

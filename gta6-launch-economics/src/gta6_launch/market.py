"""Did the stock market react? A market-model event study of Take-Two (TTWO) against the Nasdaq-100 (QQQ).

Normal return = alpha + beta x market return, fitted on a quiet estimation window. Abnormal return = actual - normal.
Cumulative abnormal return (CAR) over a window, with t = CAR / (sigma x sqrt(days)).

In this period TTWO's daily returns were only weakly related to the index (the fitted beta is close to zero), so a
market-adjusted model (abnormal = stock - market, i.e. beta = 1) is reported alongside as a robustness check.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gta6_launch.attention import load

STOCK, MARKET = "TTWO", "QQQ"
ESTIMATION_DAYS = 120
GAP_DAYS = 20  # trading days between the end of the estimation window and the first event

EVENTS = {
    "Q2 results and 'unprecedented' pre-orders (9 Nov, after the close)": ("2026-11-10", [(0, 0), (0, 1)]),
    "GTA VI launch (19 Nov)": ("2026-11-19", [(-1, 1), (0, 6), (-5, 6)]),
}


@dataclass(frozen=True)
class MarketModel:
    alpha: float
    beta: float
    sigma: float  # standard deviation of residuals (daily)
    r2: float
    sigma_adj: float  # standard deviation of (stock - market), for the market-adjusted check
    start: pd.Timestamp
    end: pd.Timestamp


def returns(prices: pd.DataFrame | None = None) -> pd.DataFrame:
    prices = load("prices") if prices is None else prices
    return prices.pct_change().dropna()


def fit(r: pd.DataFrame, first_event: pd.Timestamp) -> MarketModel:
    pos = r.index.get_indexer([first_event])[0]
    if pos < 0:
        raise ValueError(f"{first_event.date()} is not a trading day in the data")
    est = r.iloc[pos - GAP_DAYS - ESTIMATION_DAYS : pos - GAP_DAYS]
    x, y = est[MARKET].to_numpy(), est[STOCK].to_numpy()
    beta, alpha = np.polyfit(x, y, 1)
    resid = y - (alpha + beta * x)
    return MarketModel(
        alpha=float(alpha),
        beta=float(beta),
        sigma=float(resid.std(ddof=2)),
        r2=float(1 - resid.var() / y.var()),
        sigma_adj=float((y - x).std(ddof=1)),
        start=est.index[0],
        end=est.index[-1],
    )


def abnormal(r: pd.DataFrame, m: MarketModel) -> pd.Series:
    return r[STOCK] - (m.alpha + m.beta * r[MARKET])


def study(prices: pd.DataFrame | None = None) -> tuple[MarketModel, pd.DataFrame, pd.Series]:
    r = returns(prices)
    first = min(pd.Timestamp(d) for d, _ in EVENTS.values())
    m = fit(r, first)
    ar = abnormal(r, m)
    rows = []
    for name, (day, windows) in EVENTS.items():
        pos = r.index.get_indexer([pd.Timestamp(day)])[0]
        for a, b in windows:
            seg = ar.iloc[pos + a : pos + b + 1]
            n = len(seg)
            car = float(seg.sum())
            raw = float((1 + r[STOCK].iloc[pos + a : pos + b + 1]).prod() - 1)
            mkt = float((1 + r[MARKET].iloc[pos + a : pos + b + 1]).prod() - 1)
            t = car / (m.sigma * np.sqrt(n))
            # Robustness: market-adjusted model (beta fixed at 1), which needs no estimated beta.
            adj = float((r[STOCK] - r[MARKET]).iloc[pos + a : pos + b + 1].sum())
            t_adj = adj / (m.sigma_adj * np.sqrt(n))
            rows.append(
                {
                    "event": name,
                    "window": f"[{a:+d}, {b:+d}]",
                    "from": seg.index[0].date(),
                    "to": seg.index[-1].date(),
                    "days": n,
                    "ttwo_return": raw,
                    "market_return": mkt,
                    "car": car,
                    "t": t,
                    "significant_5pct": abs(t) > 1.96,
                    "car_market_adjusted": adj,
                    "t_market_adjusted": t_adj,
                }
            )
    return m, pd.DataFrame(rows), ar

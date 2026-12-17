"""Does the wait, and arriving without kit or pay, change what happens to new starters?"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats


@dataclass(frozen=True)
class OddsRatio:
    term: str
    odds_ratio: float
    low: float
    high: float
    p: float


def _odds(model, term: str) -> OddsRatio:
    ci = model.conf_int().loc[term]
    return OddsRatio(
        term,
        float(np.exp(model.params[term])),
        float(np.exp(ci[0])),
        float(np.exp(ci[1])),
        float(model.pvalues[term]),
    )


def person_weeks(cases: pd.DataFrame) -> pd.DataFrame:
    """Discrete-time survival data: one row per candidate per week they were still waiting.

    Comparing withdrawers' and starters' waits directly is biased (a withdrawal cuts the wait
    short), so instead ask: of the candidates still waiting in week w, how many withdrew that
    week? Starters leave the risk set when they start.
    """
    df = cases[cases["status"].isin(["started", "withdrew"])]
    end = df["days_to_start"].fillna(df.get("Candidate withdrew"))
    rows = []
    for (case, row), stop in zip(df.iterrows(), end, strict=True):
        if pd.isna(stop):
            continue
        weeks = int(np.ceil(max(stop, 0.01) / 7))
        for w in range(1, weeks + 1):
            rows.append(
                {
                    "case_id": case,
                    "week": w,
                    "role": row["role"],
                    "withdrew": int(row["status"] == "withdrew" and w == weeks),
                }
            )
    return pd.DataFrame(rows)


def withdrawal_model(cases: pd.DataFrame):
    """Weekly hazard of withdrawing, by week of waiting and role (logistic hazard model)."""
    pw = person_weeks(cases)
    model = smf.logit("withdrew ~ week + C(role)", data=pw).fit(disp=False)
    return model, pw


def weekly_hazard(pw: pd.DataFrame) -> pd.DataFrame:
    h = pw.groupby("week")["withdrew"].agg(at_risk="count", withdrew="sum")
    h["hazard"] = h["withdrew"] / h["at_risk"]
    return h.reset_index()


def withdrawal_probability(model, waits_days: np.ndarray, role: str) -> np.ndarray:
    """Chance a candidate who would wait `waits_days` withdraws first: 1 − Π(1 − h_w)."""
    out = []
    for wait in waits_days:
        weeks = max(1, int(np.ceil(wait / 7)))
        grid = pd.DataFrame({"week": np.arange(1, weeks + 1), "role": role})
        h = model.predict(grid).to_numpy()
        out.append(1 - np.prod(1 - h))
    return np.array(out)


def attrition_model(cases: pd.DataFrame):
    df = cases[(cases["status"] == "started") & cases["left_within_90"].notna()].copy()
    df["left"] = df["left_within_90"].astype(int)
    df["not_ready"] = (df["day_one_ready"] == 0).astype(int)
    df["weeks_waiting"] = df["days_to_start"] / 7
    model = smf.logit("left ~ not_ready + weeks_waiting + C(role) + C(region)", data=df).fit(
        disp=False
    )
    return model, df


@dataclass(frozen=True)
class Comparison:
    ready_rate: float
    not_ready_rate: float
    difference: float
    low: float
    high: float
    chi2_p: float
    n_ready: int
    n_not_ready: int


def compare_attrition(df: pd.DataFrame) -> Comparison:
    """Raw 90-day attrition, day-one ready vs not, with a Newcombe-style Wald interval."""
    a = df[df["not_ready"] == 0]["left"]
    b = df[df["not_ready"] == 1]["left"]
    p1, p2 = a.mean(), b.mean()
    se = np.sqrt(p1 * (1 - p1) / len(a) + p2 * (1 - p2) / len(b))
    table = [[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]]
    chi = stats.chi2_contingency(table)
    return Comparison(
        p1, p2, p2 - p1, p2 - p1 - 1.96 * se, p2 - p1 + 1.96 * se, float(chi.pvalue), len(a), len(b)
    )


def summary(cases: pd.DataFrame) -> dict:
    started = cases[cases["status"] == "started"]
    w_model, w_df = withdrawal_model(cases)
    a_model, a_df = attrition_model(cases)
    return {
        "cases": len(cases),
        "started": len(started),
        "withdrew": int((cases["status"] == "withdrew").sum()),
        "withdrawal_rate": float(
            (cases["status"] == "withdrew").sum()
            / cases["status"].isin(["started", "withdrew"]).sum()
        ),
        "median_days_to_start": float(started["days_to_start"].median()),
        "p90_days_to_start": float(started["days_to_start"].quantile(0.9)),
        "on_time": float(started["on_time"].mean()),
        "day_one_ready": float(started["day_one_ready"].mean()),
        "attrition_90": float(a_df["left"].mean()),
        "withdraw_per_week": _odds(w_model, "week"),
        "hazard": weekly_hazard(w_df),
        "not_ready_or": _odds(a_model, "not_ready"),
        "weeks_waiting_or": _odds(a_model, "weeks_waiting"),
        "comparison": compare_attrition(a_df),
        "billable_days_lost": float(started["billable_days_lost"].sum()),
        "withdrawal_model": w_model,
        "attrition_model": a_model,
    }

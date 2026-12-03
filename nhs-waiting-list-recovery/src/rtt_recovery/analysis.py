"""The descriptive analysis: where England stands, where the gap to the March 2027 target sits, and who is off track.

Targets (NHS England, Medium Term Planning Framework 2026/27 to 2028/29):
* National: 70% of patients waiting under 18 weeks by March 2027, 92% by March 2029.
* Each trust: "a minimum 7% improvement in 18-week performance or a minimum of 65%, whichever is greater".
  This project reads "7%" as 7 percentage points on the trust's March 2026 figure (the reading that adds up to the
  national 70%); `trust_targets(rule="relative")` gives the other reading (7% of the March 2026 figure).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from rtt_recovery import data as D

BASELINE = "2026-03"
TARGET_MONTH = "2027-03"
NATIONAL_TARGET = 0.70
STANDARD = 0.92
FLOOR = 0.65
STEP = 0.07
MIN_LIST = 1000  # trusts with smaller lists are left out of the league tables (too small to compare fairly)


def headline() -> dict:
    n = D.national()
    last, base = D.latest(), BASELINE
    year_ago = n.index[n.index.get_loc(last) - 12]
    peak52 = n["over_52"].idxmax()
    return {
        "month": last,
        "waiting": int(n.loc[last, "waiting"]),
        "pct_18": float(n.loc[last, "pct_18"]),
        "pct_18_baseline": float(n.loc[base, "pct_18"]),
        "pct_18_year_ago": float(n.loc[year_ago, "pct_18"]),
        "over_18": int(n.loc[last, "over_18"]),
        "over_52": int(n.loc[last, "over_52"]),
        "over_52_baseline": int(n.loc[base, "over_52"]),
        "over_52_peak": int(n.loc[peak52, "over_52"]),
        "over_52_peak_month": peak52,
        "over_65": int(n.loc[last, "over_65"]),
        "over_65_baseline": int(n.loc[base, "over_65"]),
        "median_weeks": float(D.median_weeks(D.bins(last))),
        "gap_to_70_pathways": int(max(0.0, NATIONAL_TARGET * n.loc[last, "waiting"] - n.loc[last, "under_18"])),
        "gap_to_70_pp": float(NATIONAL_TARGET - n.loc[last, "pct_18"]),
        "new_periods_12m": int(n["new_periods"].iloc[-12:].sum()),
        "stops_12m": int(n["stops"].iloc[-12:].sum()),
        "other_removals_12m": int(n["other_removals"].iloc[-12:].sum()),
        "providers": int(D.by("provider").query("waiting > 0").shape[0]),
    }


def flows() -> pd.DataFrame:
    """Monthly flows: referrals in, treatments out, other removals out, and the change in the list."""
    n = D.national()
    cols = ["waiting", "pct_18", "new_periods", "stops_admitted", "stops_non_admitted", "other_removals", "change"]
    return n[cols + ["over_52", "over_65", "under_18"]].copy()


def _target(base: float, rule: str) -> float:
    step = base + STEP if rule == "points" else base * (1 + STEP)
    return float(min(max(step, FLOOR), 1.0))


def trust_targets(rule: str = "points", month: str | None = None) -> pd.DataFrame:
    """Each provider's March 2027 target, where it is now, and how many more patients need to be under 18 weeks."""
    month = month or D.latest()
    now = D.by("provider", month)
    base = D.by("provider", BASELINE)[["pct_18", "waiting"]].rename(
        columns={"pct_18": "pct_18_baseline", "waiting": "waiting_baseline"}
    )
    t = now.join(base, how="inner")
    t = t[(t["waiting"] >= MIN_LIST) & (t["waiting_baseline"] >= MIN_LIST)].copy()
    t["target"] = t["pct_18_baseline"].map(lambda b: _target(b, rule))
    t["change_since_baseline"] = t["pct_18"] - t["pct_18_baseline"]
    t["needed"] = t["target"] - t["pct_18_baseline"]
    t["progress"] = np.where(t["needed"] > 0, t["change_since_baseline"] / t["needed"], 1.0)
    t["gap_pp"] = (t["target"] - t["pct_18"]).clip(lower=0)
    t["gap_pathways"] = (t["target"] * t["waiting"] - t["under_18"]).clip(lower=0).apply(np.ceil).astype(int)
    t["status"] = np.select(
        [t["pct_18"] >= t["target"], t["progress"] >= 6 / 12, t["change_since_baseline"] > 0],
        ["Met", "On track", "Behind"],
        "Going backwards",
    )
    return t.sort_index().sort_values("gap_pathways", ascending=False, kind="stable")


def status_counts(t: pd.DataFrame | None = None) -> dict[str, int]:
    t = trust_targets() if t is None else t
    nhs = t[t["type"] == "NHS trust"]
    return {k: int(v) for k, v in nhs["status"].value_counts().items()}


def pareto(t: pd.DataFrame | None = None, share: float = 0.5) -> dict:
    """How few trusts hold half of the total gap."""
    t = trust_targets() if t is None else t
    g = t["gap_pathways"].sort_index().sort_values(ascending=False, kind="stable")
    cum = g.cumsum() / g.sum()
    k = int((cum < share).sum() + 1)
    return {
        "trusts_with_gap": int((g > 0).sum()),
        "trusts_for_half": k,
        "gap_total": int(g.sum()),
        "curve": cum.tolist(),
    }


def specialties(month: str | None = None) -> pd.DataFrame:
    month = month or D.latest()
    now = D.by("specialty", month)
    base = D.by("specialty", BASELINE)
    out = now[["name", "waiting", "under_18", "over_52", "pct_18"]].copy()
    out["pct_18_baseline"] = base["pct_18"]
    out["change_pp"] = out["pct_18"] - out["pct_18_baseline"]
    out["gap_to_70"] = (NATIONAL_TARGET * out["waiting"] - out["under_18"]).clip(lower=0).apply(np.ceil).astype(int)
    out["share_of_gap"] = out["gap_to_70"] / out["gap_to_70"].sum()
    out["waiting_change"] = out["waiting"] / base["waiting"] - 1
    return out.sort_index().sort_values("gap_to_70", ascending=False, kind="stable")


def specialty_trend(code: str) -> pd.DataFrame:
    d = D.provider_month()
    t = d[d["specialty"] == code].groupby("month")[D.FLOW_COLS].sum()
    return D.add_rates(t)


def icbs(month: str | None = None) -> pd.DataFrame:
    month = month or D.latest()
    now = D.by("icb", month)
    base = D.by("icb", BASELINE)
    now["pct_18_baseline"] = base["pct_18"]
    now["change_pp"] = now["pct_18"] - now["pct_18_baseline"]
    now["gap_to_70"] = (NATIONAL_TARGET * now["waiting"] - now["under_18"]).clip(lower=0).apply(np.ceil).astype(int)
    return now.sort_index().sort_values("pct_18", kind="stable")


def funnel(t: pd.DataFrame | None = None) -> dict:
    """Funnel plot: each trust's 18-week share against its list size, with limits around England.

    With lists this large, plain binomial limits flag almost every trust, because trusts differ for real reasons
    (case mix, capacity, how the list is run), not chance. So the limits are widened for that spread with the
    additive random-effects method (Spiegelhalter, 2005): z-scores are winsorised at 10%/90%, the excess spread
    tau^2 is estimated, and limits are p +/- z * sqrt(p(1-p)/n + tau^2). A trust outside those is unusual even
    allowing for normal variation between trusts.
    """
    t = trust_targets() if t is None else t
    p = float(D.national().loc[D.latest(), "pct_18"])
    s2 = p * (1 - p) / t["waiting"]
    z = (t["pct_18"] - p) / np.sqrt(s2)
    zw = z.clip(z.quantile(0.1), z.quantile(0.9))
    n = len(t)
    phi = float((zw**2).mean())
    w = 1 / s2
    tau2 = max(0.0, (n * phi - (n - 1)) / (w.sum() - (w**2).sum() / w.sum()))
    sizes = np.geomspace(MIN_LIST, t["waiting"].max() * 1.05, 60)
    se = np.sqrt(p * (1 - p) / sizes + tau2)
    z_adj = (t["pct_18"] - p) / np.sqrt(s2 + tau2)
    return {
        "p": p,
        "tau": float(np.sqrt(tau2)),
        "sizes": sizes.tolist(),
        "lo95": (p - 1.96 * se).tolist(),
        "hi95": (p + 1.96 * se).tolist(),
        "lo998": (p - 3.09 * se).tolist(),
        "hi998": (p + 3.09 * se).tolist(),
        "outside_998_plain": int((z.abs() > 3.09).sum()),
        "below_998": int((z_adj < -3.09).sum()),
        "above_998": int((z_adj > 3.09).sum()),
        "below_95": int((z_adj < -1.96).sum()),
        "z": dict(zip(t.index, z_adj.round(3), strict=True)),
        "n": int(n),
    }


def independent_sector_share() -> dict:
    """Share of clock stops done by independent-sector providers, then and now."""
    d = D.provider_month()
    d = d[d["specialty"] == D.TOTAL].merge(D.providers()[["provider", "type"]], on="provider")
    d["stops"] = d["stops_admitted"] + d["stops_non_admitted"]
    m = d.pivot_table(index="month", columns="type", values="stops", aggfunc="sum")
    share = m["Independent sector"] / m.sum(axis=1)
    return {"months": share.index.tolist(), "share": share.tolist()}


def spotlight() -> pd.DataFrame:
    """Neurology, dermatology and rheumatology: the specialties where UCB's medicines are used."""
    rows = []
    for code, name in D.SPOTLIGHT.items():
        tr = specialty_trend(code)
        last, base = tr.loc[D.latest()], tr.loc[BASELINE]
        rows.append(
            {
                "code": code,
                "name": name,
                "waiting": int(last["waiting"]),
                "pct_18": float(last["pct_18"]),
                "pct_18_baseline": float(base["pct_18"]),
                "over_52": int(last["over_52"]),
                "waiting_change": float(last["waiting"] / base["waiting"] - 1),
                "median_weeks": float(D.median_weeks(D.bins(D.latest(), code))),
            }
        )
    return pd.DataFrame(rows)


def march_push() -> dict:
    """What changed in March 2026, the month of the 65% interim target, and what happened after."""
    n = D.national()
    before = n.loc["2025-10":"2026-02"]
    mar = n.loc["2026-03"]
    after = n.loc["2026-04" : D.latest()]
    return {
        "stops_march": int(mar["stops"]),
        "stops_avg_before": float(before["stops"].mean()),
        "removals_march": int(mar["other_removals"]),
        "removals_avg_before": float(before["other_removals"].mean()),
        "over_52_march": int(mar["over_52"]),
        "over_52_now": int(n.loc[D.latest(), "over_52"]),
        "over_65_march": int(mar["over_65"]),
        "over_65_now": int(n.loc[D.latest(), "over_65"]),
        "pct_after_avg": float(after["pct_18"].mean()),
    }

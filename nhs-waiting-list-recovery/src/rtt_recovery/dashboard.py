"""Build the interactive dashboard: one self-contained HTML page (site/index.html) for GitHub Pages.

Every number is computed here from the data and models and embedded as JSON; the explanatory text for each chart is
written here too, with its numbers filled in, so the page and the briefing always agree. The scenario planner and
option weights recompute in the browser with web/model.js, which tests/test_dashboard.py checks against model.py.
"""

from __future__ import annotations

import json
import math
from importlib import resources
from pathlib import Path

import numpy as np

from rtt_recovery import analysis as A
from rtt_recovery import data as D
from rtt_recovery import model as M
from rtt_recovery import options as O
from rtt_recovery import quality

REPO = "https://github.com/Atharv1414/daily-projects/tree/main/nhs-waiting-list-recovery"
BLOB = "https://github.com/Atharv1414/daily-projects/blob/main/nhs-waiting-list-recovery/"
LIVE = "https://atharv1414.github.io/nhs-waiting-list-recovery/"
SOURCE = "https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/"


def asset(name: str) -> str:
    return resources.files("rtt_recovery").joinpath("web", name).read_text(encoding="utf-8")


def _clean(o):
    """JSON-safe, rounded to 6 significant figures so the page is stable across platforms."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return [_clean(v) for v in o.tolist()]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, float | np.floating):
        f = float(o)
        if not math.isfinite(f):
            return None
        return float(f"{f:.6g}")
    return o


def month_name(m: str, short: bool = False) -> str:
    y, mo = m.split("-")
    names = "January February March April May June July August September October November December".split()
    n = names[int(mo) - 1]
    return f"{n[:3] if short else n} {y}"


def pct(x: float, nd: int = 1) -> str:
    return f"{x * 100:.{nd}f}%"


def num(x: float) -> str:
    return f"{x:,.0f}"


def mil(x: float, nd: int = 2) -> str:
    return f"{x / 1e6:.{nd}f}m"


# ------------------------------------------------------------------ model inputs shared with the browser


def model_inputs() -> dict:
    start = D.latest()
    plan = M.forecast_plan("2029-03")
    return {
        "start_month": start,
        "start": D.bins(start),
        "profile": M.profile_before(start),
        "stay": M.stay_before(start),
        "months": plan.months,
        "inflow": plan.inflow,
        "exits": plan.exits,
        "band": {"breach": list(M.BREACH_BAND), "long": M.LONG_BAND, "validation_from": M.VALIDATION_FROM},
        "plan_note": plan.note,
    }


def cost_inputs() -> dict:
    out = {"admitted_share": O.admitted_share(), "reviewed": float(D.bins(D.latest())[M.VALIDATION_FROM :].sum())}
    for a in O.ASSUMPTIONS:
        out[a.key] = a.base
    return out


# ------------------------------------------------------------------ the payload


def payload(agent_runs: list[dict] | None = None, eval_summary: dict | None = None) -> dict:
    h = A.headline()
    n = A.flows()
    t = A.trust_targets()
    nhs = t[t["type"] == "NHS trust"]
    counts = A.status_counts(t)
    par = A.pareto(nhs)
    fun = A.funnel(t)
    sp = A.specialties()
    icb = A.icbs()
    push = A.march_push()
    spot = A.spotlight()
    ind = A.independent_sector_share()
    latest = D.latest()

    # trust detail: trend and specialty split for the explorer
    pm = D.provider_month()
    keep = set(t.index)
    tr = pm[(pm["specialty"] == D.TOTAL) & pm["provider"].isin(keep)].copy()
    tr["pct"] = tr["under_18"] / tr["waiting"]
    trend = {
        p: {"m": g["month"].tolist(), "pct": g["pct"].round(4).tolist(), "w": g["waiting"].tolist()}
        for p, g in tr.groupby("provider")
    }
    sx = pm[(pm["month"] == latest) & (pm["specialty"] != D.TOTAL) & pm["provider"].isin(keep) & (pm["waiting"] > 0)]
    split = {
        p: [[s, int(w), int(u)] for s, w, u in g[["specialty", "waiting", "under_18"]].itertuples(index=False)]
        for p, g in sx.groupby("provider")
    }

    trusts = [
        {
            "code": code,
            "name": r["name"],
            "icb": r["icb"],
            "type": r["type"],
            "waiting": int(r["waiting"]),
            "base": r["pct_18_baseline"],
            "pct": r["pct_18"],
            "target": r["target"],
            "gap": int(r["gap_pathways"]),
            "status": r["status"],
            "over_52": int(r["over_52"]),
            "z": fun["z"].get(code),
        }
        for code, r in t.iterrows()
    ]

    ops = O.appraise()
    scores = O.scores(ops)
    options = [
        {
            "key": o.key,
            "name": o.name,
            "what": o.what,
            "pct": o.pct_mar27,
            "over_52": o.over52_mar27,
            "waiting": o.waiting_mar27,
            "extra": o.extra_pathways,
            "cost": o.cost_gbp,
            "note": o.note,
            "scores": scores[o.key],
            "scenario": {
                "extra_activity": o.scenario.extra_activity,
                "focus": o.scenario.focus,
                "demand_change": o.scenario.demand_change,
                "validation": o.scenario.validation,
            },
        }
        for o in ops
        if not o.key.startswith("_")
    ]
    low_high = {case: {o.key: o.cost_gbp for o in O.appraise(case)} for case in ("low", "high")}

    req = {f: M.required_activity(f) for f in M.FOCUS}
    base = M.run(end="2029-03")
    backtests = [M.backtest(s) for s in ("2025-06", "2025-09", "2025-12", "2026-03")]

    bins_latest = {c: D.bins(latest, c)[:60].tolist() for c in [D.TOTAL, *D.SPOTLIGHT]}
    spot_trend = {
        c: A.specialty_trend(c)[["pct_18", "waiting", "over_52"]].reset_index().to_dict("list") for c in D.SPOTLIGHT
    }

    qc = quality.checks()
    text = explanations(h, counts, par, fun, sp, icb, push, spot, ind, req, ops, backtests, t, base)

    return _clean(
        {
            "meta": {
                "latest": latest,
                "latest_name": month_name(latest),
                "first": D.months()[0],
                "repo": REPO,
                "blob": BLOB,
                "live": LIVE,
                "source": SOURCE,
            },
            "headline": h,
            "status_counts": counts,
            "national": {"months": n.index.tolist(), **{c: n[c].tolist() for c in n.columns}},
            "specialties": sp.reset_index().to_dict("records"),
            "icbs": icb.reset_index()[
                ["icb", "waiting", "pct_18", "pct_18_baseline", "change_pp", "gap_to_70", "over_52"]
            ].to_dict("records"),
            "trusts": trusts,
            "trend": trend,
            "split": split,
            "specialty_names": D.specialties(),
            "pareto": {k: par[k] for k in ("trusts_with_gap", "trusts_for_half", "gap_total", "curve")},
            "funnel": {k: v for k, v in fun.items() if k != "z"},
            "independent": ind,
            "push": push,
            "spotlight": spot.to_dict("records"),
            "spot_trend": spot_trend,
            "bins_latest": bins_latest,
            "model": model_inputs(),
            "costs": cost_inputs(),
            "assumptions": [a.__dict__ for a in O.ASSUMPTIONS],
            "focus_labels": M.FOCUS,
            "required": req,
            "baseline_forecast": {
                "months": base.months,
                "pct_18": base.pct_18,
                "waiting": base.waiting,
                "over_52": base.over_52,
            },
            "backtests": [
                {"start": b.start, "months": b.months, "predicted": b.predicted, "actual": b.actual, "mae": b.mae_pp}
                for b in backtests
            ],
            "options": options,
            "option_costs": low_high,
            "criteria": {k: {"label": v[0], "weight": v[1]} for k, v in O.CRITERIA.items()},
            "agent": {"runs": agent_runs or [], "evals": eval_summary or {}},
            "quality": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in qc],
            "text": text,
        }
    )


# ------------------------------------------------------------------ the words on the page


def explanations(h, counts, par, fun, sp, icb, push, spot, ind, req, ops, backtests, t, base) -> dict:
    """What each chart shows, how to read it, and what it means, with the numbers filled in."""
    latest = month_name(h["month"])
    nat = D.national()
    top4 = sp.head(4)
    top4_share = float(top4["share_of_gap"].sum())
    worst_icb, best_icb = icb.iloc[0].astype(object), icb.iloc[-1].astype(object)
    worst_icb["icb"], best_icb["icb"] = icb.index[0], icb.index[-1]
    pk = {o.key: o for o in ops}
    behind = counts.get("Behind", 0) + counts.get("Going backwards", 0)
    total_nhs = sum(counts.values())
    derm = spot.set_index("code").loc["C_330"]
    neuro = spot.set_index("code").loc["C_400"]
    rheum = spot.set_index("code").loc["C_410"]
    mae = np.mean([b.mae_pp for b in backtests if b.start in ("2025-06", "2026-03")])
    push_bt = next(b for b in backtests if b.start == "2025-12")
    yr = nat.iloc[-12:]
    mar29 = base.at("2029-03")["pct_18"]
    rob = O.robustness()
    return {
        "lede": (
            f"In {latest}, <b>{mil(h['waiting'])}</b> referrals were waiting for planned hospital care in England and "
            f"<b>{pct(h['pct_18'])}</b> had waited under 18 weeks. The NHS hit its 65% interim target in March 2026, "
            f"then stalled. The next target is <b>70% by March 2027</b>; at the current rate, England gets to about "
            f"{pct(M.run().at('2027-03')['pct_18'])}. This dashboard finds where the gap is, tests five ways to close "
            "it, and lets you ask an AI analyst about any trust or specialty."
        ),
        "kpi": {
            "pct": f"{pct(h['pct_18_baseline'])} in March 2026; {pct(h['pct_18_year_ago'])} a year earlier",
            "gap": f"patients who need to move under 18 weeks to reach 70% now ({h['gap_to_70_pp'] * 100:.1f} points)",
            "w52": f"{num(h['over_52_baseline'])} in March 2026; peak {num(h['over_52_peak'])} "
            f"({month_name(h['over_52_peak_month'], True)})",
            "w65": f"{num(h['over_65_baseline'])} in March 2026: more than doubled",
            "trusts": f"of {total_nhs} large NHS trusts are behind their March 2027 target or going backwards",
            "median": "half of patients have waited less than this",
        },
        "trend": {
            "what": "The share of patients on the waiting list who have waited under 18 weeks, each month, with the "
            "65% interim target (March 2026) and the 70% target (March 2027). The 92% standard, due March 2029, "
            "is off the top of this chart.",
            "how": "Each point is a month-end snapshot; higher is better. The dashed lines are targets, the shaded "
            "band is the year to March 2027, and the dotted grey line is the model's forecast if hospitals carry "
            "on as now (see the scenario planner).",
            "so": f"The share rose from {pct(nat['pct_18'].iloc[0])} in {month_name(nat.index[0])} to "
            f"{pct(nat.loc['2026-03', 'pct_18'])} in March 2026, when the interim target was due, then flattened: "
            f"the six months since averaged {pct(push['pct_after_avg'])}. Reaching 70% needs about "
            f"{h['gap_to_70_pp'] * 100:.1f} more points in six months, faster than any six months so far.",
        },
        "list": {
            "what": "The size of the waiting list (pathways, left axis) and the number waiting over 52 weeks "
            "(right axis).",
            "how": "A pathway is one referral waiting for treatment; one person can have more than one. The list "
            "counts trusts that reported; NHS England's headline adds estimates for the few that did not.",
            "so": f"The list has shrunk slowly, from {mil(nat['waiting'].iloc[0])} to {mil(h['waiting'])}. Waits over "
            f"52 weeks fell from {num(h['over_52_peak'])} to {num(push['over_52_march'])} by March 2026, but have "
            f"risen every month since, to {num(h['over_52'])}; waits over 65 weeks went from "
            f"{num(push['over_65_march'])} to {num(push['over_65_now'])}.",
        },
        "flow": {
            "what": "What goes on and off the list each month: new referrals (clock starts) against treatments "
            "(clock stops, split into admitted and outpatient) and other removals.",
            "how": "Other removals are worked out: referrals minus treatments minus the change in the list. They "
            "are mostly validation (patients who no longer need care, were treated elsewhere, or were "
            "recorded twice). If the bars above zero beat those below, the list grows.",
            "so": f"In the last 12 months {mil(yr['new_periods'].sum(), 1)} referrals joined, {mil(yr['stops'].sum(), 1)} "
            f"were treated and {mil(yr['other_removals'].sum(), 1)} left for other reasons. So about one exit in "
            f"{(yr['stops'].sum() + yr['other_removals'].sum()) / yr['other_removals'].sum():.0f} is not a "
            "treatment: validation is doing real work in keeping the list flat.",
        },
        "push": {
            "what": "March 2026, the deadline for the 65% interim target, against the five months before.",
            "how": "Compare March with the average of October to February.",
            "so": f"March had {num(push['stops_march'])} treatments ({push['stops_march'] / push['stops_avg_before'] - 1:+.0%} "
            f"on the months before) and {num(push['removals_march'])} other removals "
            f"({push['removals_march'] / push['removals_avg_before'] - 1:+.0%}). That year-end push got the target "
            f"over the line, but it was a push, not a new pace: since then waits over 52 weeks are up "
            f"{push['over_52_now'] / push['over_52_march'] - 1:.0%} and waits over 65 weeks "
            f"{push['over_65_now'] / push['over_65_march'] - 1:.0%}.",
        },
        "status": {
            "what": "Each large NHS trust (1,000+ pathways) against its own March 2027 target.",
            "how": "Target = March 2026 share + 7 points, or 65% if higher. 'On track' means at least half of the "
            "improvement has happened by September (half the year gone); 'Behind' means some improvement but "
            "less than half; 'Going backwards' means lower than in March 2026.",
            "so": f"{behind} of {total_nhs} trusts are behind or going backwards; only "
            f"{counts.get('Met', 0) + counts.get('On track', 0)} are on track or there already.",
        },
        "specialty": {
            "what": "How many more patients each specialty needs under 18 weeks to reach 70% on its own list.",
            "how": "Gap = 70% of the specialty's list minus those already under 18 weeks. The label shows the "
            "specialty's share now. Specialties above 70% add nothing to the gap.",
            "so": f"Four specialties hold {pct(top4_share, 0)} of the gap: "
            + ", ".join(f"{r['name']} ({num(r['gap_to_70'])})" for _, r in top4.iterrows())
            + ". These are surgical specialties with long waits for operations: extra theatre capacity there "
            "moves the national number most.",
        },
        "pareto": {
            "what": "How concentrated the gap is: trusts sorted from the largest gap to the smallest, and the "
            "running share of the total gap they hold.",
            "how": "Read across from 50% to see how many trusts hold half of the gap.",
            "so": f"{par['trusts_for_half']} of {par['trusts_with_gap']} NHS trusts with a gap hold half of the "
            f"{num(par['gap_total'])}-pathway total. Support aimed at those trusts covers most of the problem.",
        },
        "funnel": {
            "what": "Every provider's 18-week share against the size of its list, with limits that show the "
            "normal spread between providers.",
            "how": f"England's share ({pct(fun['p'])}) is the middle line. Plain statistical limits would flag "
            f"{fun['outside_998_plain']} of {fun['n']} providers, because providers differ for real reasons, so the "
            "limits are widened for that normal spread (random-effects funnel). Below the outer line is unusual "
            "even then. Hover for the provider.",
            "so": f"{fun['below_998']} providers sit below the outer (99.8%) limit and {fun['below_95']} below the "
            "inner (95%) one; the providers far above are mostly independent-sector clinics with short, simple "
            "lists. A low point is a question to ask the trust, not a verdict.",
        },
        "icb": {
            "what": "Each integrated care board's (ICB) 18-week share now, and the change since March 2026.",
            "how": "An ICB plans and pays for care in its area; its figure covers the providers based there.",
            "so": f"{worst_icb['icb']} is lowest at {pct(worst_icb['pct_18'])}; {best_icb['icb']} highest at "
            f"{pct(best_icb['pct_18'])}. {int((icb['change_pp'] < 0).sum())} of {len(icb)} ICBs are lower than in "
            "March 2026.",
        },
        "independent": {
            "what": "The independent sector's share of all treatments (clock stops) paid for by the NHS.",
            "how": "Independent providers are private hospitals and clinics treating NHS patients for free.",
            "so": f"Their share has been steady at about {pct(ind['share'][-1], 0)}, so the independent sector is "
            "being used at a constant level, not as extra surge capacity.",
        },
        "spotlight": {
            "intro": "Neurology (epilepsy), dermatology (psoriasis, hidradenitis suppurativa) and rheumatology "
            "(rheumatoid arthritis, axial spondyloarthritis) are where UCB's medicines are prescribed. Patients "
            "start most of these medicines after a specialist appointment, so a long wait to see a specialist "
            "is a long wait for treatment.",
            "so": f"Dermatology's list has grown {pct(derm['waiting_change'], 0)} since March 2026 to "
            f"{num(derm['waiting'])}, even though its 18-week share rose to {pct(derm['pct_18'])}; neurology is the "
            f"slowest of the three at {pct(neuro['pct_18'])} (median {neuro['median_weeks']:.1f} weeks); "
            f"rheumatology is above 70% at {pct(rheum['pct_18'])}.",
            "dist_how": "The latest list by weeks waited. Bars left of the line (18 weeks) count towards the "
            "target. A long right tail means many long waiters.",
            "trend_how": "Each specialty's 18-week share each month.",
        },
        "model": {
            "what": "A forecast of England's 18-week share to March 2027 under the options you choose.",
            "how": "The model holds the list as 105 weekly cohorts, ages them each week, takes out patients at the "
            "volume hospitals treated in the same month last year (plus the extra you add), and adds new "
            "referrals. Who leaves is measured from how each wait band shrank in the last six months. Change the "
            "controls and it reruns in your browser.",
            "so": f"If the next six months look like the same months last year, England reaches "
            f"{pct(M.run().at('2027-03')['pct_18'])} in March 2027. Reaching 70% needs about "
            f"{pct(req['as_today'])} more treatments spread like today, or {pct(req['about_to_breach'])} if aimed "
            "at patients at 12-17 weeks before they pass 18.",
            "backtest": f"Tested on the past: starting from June 2025 and March 2026 with the volumes that "
            f"followed, it was within {mae:.1f} points on average over six months. Starting from December 2025 it "
            f"under-called March 2026 by {abs(push_bt.end_error_pp):.1f} points: the year-end push is behaviour a "
            "model of normal activity does not foresee, so treat the forecast as 'if hospitals keep working as "
            "they have been'.",
            "long": f"Carrying the same pattern on to March 2029 gives {pct(mar29)}, far short of the 92% standard.",
        },
        "options": {
            "what": "Five options for reaching 70% by March 2027, run through the model and costed.",
            "how": "Impact and 52-week waits come from the model; costs use the assumptions below (low / base / "
            "high); deliverability and fairness are judgements. Move the weights to see if the ranking changes.",
            "so": f"No single cheap lever is enough: validation reaches {pct(pk['validation'].pct_mar27)} and "
            f"referral management {pct(pk['demand'].pct_mar27)}. Buying {pct(pk['activity'].scenario.extra_activity)} "
            f"more activity reaches 70% for about £{pk['activity'].cost_gbp / 1e6:,.0f}m. The targeted package "
            f"(validation, referral management and {pct(pk['package'].scenario.extra_activity)} more activity aimed at "
            f"patients at 12-17 weeks) reaches 70% for about £{pk['package'].cost_gbp / 1e6:,.0f}m, "
            f"{1 - pk['package'].cost_gbp / pk['activity'].cost_gbp:.0%} less, and ranks first under the default "
            "weights.",
            "robust": f"Is the ranking robust? Reaching 70% is a requirement, so only the two options that reach "
            f"it are compared: across {rob['draws']:,} random weightings the targeted package ranks first in "
            f"{rob['feasible']['package']:.0%} and buying activity spread like today in "
            f"{rob['feasible']['activity']:.0%}. The package wins whenever cost and deliverability together count "
            "for more than 52-week waits and fairness; a board that puts long waits and fairness first should "
            "buy activity spread like today instead.",
            "risk": "Aiming activity at patients about to pass 18 weeks is the classic way to game a waiting-time "
            "target: it can push long waiters and urgent cases back. The package only works if it is done in "
            "clinical priority order, with 52-week waits tracked alongside the 18-week share.",
        },
        "agent": {
            "what": "An AI analyst that answers questions about the waiting list with tools: SQL over the data, "
            "trust and specialty profiles, the forecast model and the options appraisal.",
            "how": "Each run shows the question, every tool call with its input and output, and the answer. A "
            "check traces every number in the answer back to a tool result; saving a briefing needs a person's "
            "approval.",
            "honest": "These runs use the offline planner, a rule-based stand-in for the model, so the page and the "
            "tests run without an API key. With ANTHROPIC_API_KEY set, the same loop, tools, guardrails and "
            "evaluation run with Claude.",
        },
    }


# ------------------------------------------------------------------ build


def build(out: Path, agent_runs: list[dict] | None = None, eval_summary: dict | None = None) -> Path:
    data = payload(agent_runs, eval_summary)
    html = asset("template.html")
    html = html.replace("__MODEL_JS__", asset("model.js"))
    html = html.replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    for k, v in {"__LIVE__": LIVE, "__REPO__": REPO, "__BLOB__": BLOB, "__SOURCE__": SOURCE}.items():
        html = html.replace(k, v)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out

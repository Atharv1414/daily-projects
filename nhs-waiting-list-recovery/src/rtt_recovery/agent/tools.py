"""The analyst agent's tools: what it may look at and do, each with a JSON schema and a plain Python function.

Read tools answer from the real data and the cohort model; the one write tool (`save_briefing`) needs a person's
approval. Results are kept small and rounded so the model reads them easily and the grounding check can trace them.
"""

from __future__ import annotations

import difflib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from rtt_recovery import analysis as A
from rtt_recovery import data as D
from rtt_recovery import model as M
from rtt_recovery import options as O
from rtt_recovery import warehouse as W
from rtt_recovery.agent import guard


def _r(x, nd=6):
    if isinstance(x, float):
        return round(x, nd)
    return x


def _records(df: pd.DataFrame, nd: int = 6) -> list[dict]:
    return [{k: _r(v.item() if hasattr(v, "item") else v, nd) for k, v in row.items()} for row in df.to_dict("records")]


ALIASES = {
    "ent": "C_120",
    "ear nose and throat": "C_120",
    "t&o": "C_110",
    "orthopaedics": "C_110",
    "orthopaedic": "C_110",
    "trauma": "C_110",
    "gynae": "C_502",
    "eyes": "C_130",
    "skin": "C_330",
    "epilepsy": "C_400",
}


class Approval:
    """Decides whether a write may go ahead. The default refuses: a person must approve each save."""

    def __init__(self, decide: Callable[[str], bool] | None = None, approver: str = ""):
        self.decide = decide or (lambda _summary: False)
        self.approver = approver
        self.log: list[dict] = []

    def ask(self, summary: str) -> bool:
        ok = bool(self.decide(summary))
        self.log.append({"summary": summary, "approved": ok, "approver": self.approver if ok else ""})
        return ok


@dataclass
class Toolbox:
    approval: Approval = field(default_factory=Approval)
    out_dir: Path = D.ROOT / "reports" / "briefings"
    calls: list[dict] = field(default_factory=list)

    # ------------------------------------------------------------ schemas
    @property
    def schemas(self) -> list[dict]:
        return [
            {
                "name": "describe_data",
                "description": "List the tables and views you can query with run_sql, their columns, and the "
                "months covered. Call this first if you are unsure where a number lives.",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "run_sql",
                "description": "Run one read-only DuckDB SELECT over the RTT tables and views. At most 200 rows "
                "come back. Shares are fractions (0.659 = 65.9%). Use specialty = 'C_999' for all specialties.",
                "input_schema": {
                    "type": "object",
                    "properties": {"sql": {"type": "string", "description": "A single SELECT statement."}},
                    "required": ["sql"],
                },
            },
            {
                "name": "find_provider",
                "description": "Find a hospital trust or independent provider by (part of) its name; returns codes.",
                "input_schema": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}},
                    "required": ["name"],
                },
            },
            {
                "name": "trust_profile",
                "description": "A provider's 18-week performance, March 2027 target, status, list size, long waits, "
                "12-month trend and the specialties with the biggest gap.",
                "input_schema": {
                    "type": "object",
                    "properties": {"provider": {"type": "string", "description": "Provider code, e.g. RAJ."}},
                    "required": ["provider"],
                },
            },
            {
                "name": "specialty_profile",
                "description": "England's figures for one specialty (name or code): list, 18-week share now and in "
                "March 2026, 52-week waits, median wait, share of the national gap.",
                "input_schema": {
                    "type": "object",
                    "properties": {"specialty": {"type": "string"}},
                    "required": ["specialty"],
                },
            },
            {
                "name": "run_scenario",
                "description": "Forecast England's 18-week share, list size and 52-week waits to March 2027 with "
                "the cohort model, for a mix of extra activity, its focus, referral change and one-off "
                "validation. Returns the forecast and the cost.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "extra_activity": {"type": "number", "description": "0.05 = 5% more clock stops."},
                        "focus": {"type": "string", "enum": list(M.FOCUS)},
                        "demand_change": {"type": "number", "description": "-0.02 = 2% fewer referrals."},
                        "validation": {"type": "number", "description": "Share of 12+ week pathways removed."},
                    },
                },
            },
            {
                "name": "compare_options",
                "description": "The five costed options for reaching 70% by March 2027, with model results, "
                "costs and weighted scores.",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "save_briefing",
                "description": "Save a briefing note to the shared folder. A person must approve it first; if "
                "they decline, say so and do not retry.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "audience": {"type": "string"},
                        "body": {"type": "string", "description": "Markdown, under 400 words."},
                    },
                    "required": ["title", "audience", "body"],
                },
            },
        ]

    # ------------------------------------------------------------ dispatch
    def call(self, name: str, args: dict) -> tuple[dict, bool]:
        fn = getattr(self, f"t_{name}", None)
        if fn is None or name not in {s["name"] for s in self.schemas}:
            result, err = {"error": f"unknown tool '{name}'"}, True
        else:
            try:
                result, err = fn(**(args or {})), False
            except guard.Blocked as exc:
                result, err = {"error": f"blocked: {exc}"}, True
            except (TypeError, ValueError, KeyError) as exc:
                result, err = {"error": str(exc)}, True
        self.calls.append({"tool": name, "input": args, "output": result, "error": err})
        return result, err

    # ------------------------------------------------------------ tools
    def t_describe_data(self) -> dict:
        ms = D.months()
        return {"months": f"{ms[0]} to {ms[-1]}", "latest": ms[-1], "tables": W.describe()}

    def t_run_sql(self, sql: str) -> dict:
        safe = guard.check_sql(sql)
        try:
            df = W.query(safe)
        except Exception as exc:  # DuckDB errors go back to the model so it can fix its SQL
            raise ValueError(f"SQL error: {str(exc).splitlines()[0]}") from None
        return {"rows": _records(df), "row_count": len(df), "capped": len(df) == guard.MAX_ROWS}

    def t_find_provider(self, name: str) -> dict:
        p = D.providers()
        q = name.lower()
        hits = p[p["name"].str.lower().str.contains(q, regex=False) | (p["provider"].str.lower() == q)]
        if hits.empty:
            close = difflib.get_close_matches(name.title(), p["name"].tolist(), n=5, cutoff=0.5)
            hits = p[p["name"].isin(close)]
        return {"matches": _records(hits.head(10)[["provider", "name", "icb", "type"]])}

    def t_trust_profile(self, provider: str) -> dict:
        provider = provider.upper().strip()
        t = A.trust_targets()
        if provider not in t.index:
            raise KeyError(f"no provider {provider} with 1,000+ pathways; use find_provider")
        row = t.loc[provider]
        d = D.provider_month()
        trend = d[(d["provider"] == provider) & (d["specialty"] == D.TOTAL)].set_index("month").iloc[-12:]
        trend = D.add_rates(trend)
        spec = d[(d["provider"] == provider) & (d["month"] == D.latest()) & (d["specialty"] != D.TOTAL)].copy()
        spec["gap"] = (row["target"] * spec["waiting"] - spec["under_18"]).clip(lower=0)
        spec["pct_18"] = spec["under_18"] / spec["waiting"]
        spec["name"] = spec["specialty"].map(D.specialties())
        top = spec.sort_values("gap", ascending=False).head(5)
        rank = int(list(t.index).index(provider)) + 1
        return {
            "provider": provider,
            "name": row["name"],
            "icb": row["icb"],
            "type": row["type"],
            "month": D.latest(),
            "waiting": int(row["waiting"]),
            "pct_18": _r(float(row["pct_18"])),
            "pct_18_march_2026": _r(float(row["pct_18_baseline"])),
            "target_march_2027": _r(float(row["target"])),
            "gap_pathways": int(row["gap_pathways"]),
            "gap_rank_of": f"{rank} of {len(t)}",
            "status": row["status"],
            "over_52": int(row["over_52"]),
            "trend": [
                {"month": m, "pct_18": _r(float(r.pct_18)), "waiting": int(r.waiting)} for m, r in trend.iterrows()
            ],
            "biggest_gaps": [
                {
                    "specialty": r["name"],
                    "waiting": int(r["waiting"]),
                    "pct_18": _r(float(r["pct_18"])),
                    "gap": int(round(r["gap"])),
                }
                for _, r in top.iterrows()
            ],
        }

    def t_specialty_profile(self, specialty: str) -> dict:
        names = D.specialties()
        key = specialty.strip().lower()
        code = specialty.upper() if specialty.upper() in names else ALIASES.get(key)
        if code is None:
            hit = [c for c, n in names.items() if key in n.lower() and c != D.TOTAL]
            if not hit:
                match = difflib.get_close_matches(specialty.title(), list(names.values()), n=1, cutoff=0.6)
                hit = [c for c, n in names.items() if match and n == match[0]]
            if not hit:
                raise KeyError(f"no specialty like '{specialty}'")
            code = hit[0]
        s = A.specialties()
        if code not in s.index:
            raise KeyError("use a single specialty, not the total")
        row = s.loc[code]
        tr = A.specialty_trend(code)
        return {
            "specialty": code,
            "name": names[code],
            "month": D.latest(),
            "waiting": int(row["waiting"]),
            "pct_18": _r(float(row["pct_18"])),
            "pct_18_march_2026": _r(float(row["pct_18_baseline"])),
            "change_since_march_2026": _r(float(row["change_pp"])),
            "waiting_change_since_march_2026": _r(float(row["waiting_change"])),
            "over_52": int(row["over_52"]),
            "median_weeks": round(float(D.median_weeks(D.bins(D.latest(), code))), 1),
            "gap_to_70": int(row["gap_to_70"]),
            "share_of_national_gap": _r(float(row["share_of_gap"])),
            "gap_rank_of": f"{list(s.index).index(code) + 1} of {len(s)}",
            "trend": [{"month": m, "pct_18": _r(float(r.pct_18))} for m, r in tr.iloc[-12:].iterrows()],
        }

    def t_run_scenario(
        self, extra_activity: float = 0.0, focus: str = "as_today", demand_change: float = 0.0, validation: float = 0.0
    ) -> dict:
        if not (0 <= extra_activity <= 0.5 and -0.2 <= demand_change <= 0.2 and 0 <= validation <= 0.2):
            raise ValueError("extra_activity 0-0.5, demand_change -0.2-0.2, validation 0-0.2")
        scn = M.Scenario(extra_activity, focus, demand_change, validation)
        r = M.run(scn)
        base = M.run()
        plan = M.forecast_plan("2027-03")
        extra, cost = O._cost(scn, plan)
        at, b = r.at("2027-03"), base.at("2027-03")
        return {
            "inputs": {
                "extra_activity": extra_activity,
                "focus": M.FOCUS[focus],
                "demand_change": demand_change,
                "validation": validation,
            },
            "march_2027": {"pct_18": _r(at["pct_18"]), "waiting": int(at["waiting"]), "over_52": int(at["over_52"])},
            "baseline_march_2027": {
                "pct_18": _r(b["pct_18"]),
                "waiting": int(b["waiting"]),
                "over_52": int(b["over_52"]),
            },
            "meets_70": bool(at["pct_18"] >= A.NATIONAL_TARGET),
            "extra_pathways": int(round(extra)),
            "cost_gbp": int(round(cost, -5)),
            "monthly": [{"month": m, "pct_18": _r(p)} for m, p in zip(r.months, r.pct_18, strict=True)],
            "model_note": "Cohort model; back-tests within about 1 point over six months, except around target "
            "deadlines, when trusts make an extra push the model does not foresee.",
        }

    def t_compare_options(self) -> dict:
        ops = O.appraise()
        sc = O.scores(ops)
        return {
            "target": "70% within 18 weeks by March 2027",
            "options": [
                {
                    "option": o.name,
                    "what": o.what,
                    "pct_18_march_2027": _r(o.pct_mar27),
                    "over_52_march_2027": int(o.over52_mar27),
                    "extra_pathways": int(round(o.extra_pathways)),
                    "cost_gbp": int(round(o.cost_gbp, -5)),
                    "weighted_score": round(O.weighted(sc[o.key]), 2),
                    "note": o.note,
                }
                for o in ops
                if not o.key.startswith("_")
            ],
            "scoring": "Impact 35%, cost 25%, 52-week waits 15%, deliverability 15%, fairness 10% (1-5 scale). "
            "Deliverability and fairness are judgements.",
        }

    def t_save_briefing(self, title: str, audience: str, body: str) -> dict:
        if guard.looks_like_injection(body) or guard.looks_like_injection(title):
            raise guard.Blocked("the briefing contains text that tries to change the agent's rules")
        if len(body.split()) > 600:
            raise ValueError("keep the briefing under 400 words")
        summary = f"Save briefing '{title}' for {audience} ({len(body.split())} words)"
        if not self.approval.ask(summary):
            return {"saved": False, "reason": "a person declined or did not approve the save"}
        self.out_dir.mkdir(parents=True, exist_ok=True)
        slug = "".join(c if c.isalnum() else "-" for c in title.lower()).strip("-")[:60]
        path = self.out_dir / f"{slug}.md"
        path.write_text(f"# {title}\n\n_For: {audience}. Approved by: {self.approval.approver}._\n\n{body}\n")
        return {"saved": True, "path": path.name}


def dumps(obj) -> str:
    return json.dumps(obj, default=str)

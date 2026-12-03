"""The 'brain' behind the agent loop: Claude through the Anthropic API, or an offline planner.

Both return the same thing, content blocks in the Messages API shape (text / tool_use), so the loop, tools,
guardrails, traces and evals are identical whichever runs. The offline planner is a transparent stand-in: it picks
tools with simple rules and writes answers from templates filled only with tool results. It lets the whole agent run
in CI and in the dashboard without an API key; it is not a substitute for the model's judgement.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

DEFAULT_MODEL = "claude-sonnet-5-5"


@dataclass
class Reply:
    content: list[dict[str, Any]]
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def text(self) -> str:
        return "\n".join(b["text"] for b in self.content if b.get("type") == "text").strip()

    @property
    def tool_calls(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]


class Claude:
    """Calls Claude with native tool use. Needs ANTHROPIC_API_KEY; AGENT_MODEL picks the model."""

    name = "claude"

    def __init__(self, model: str | None = None, max_tokens: int = 4000):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY is not set; use the offline planner (--offline)")
        import anthropic

        self.client = anthropic.Anthropic(max_retries=3)
        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        r = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system, messages=messages, tools=tools
        )
        content = [b.model_dump(mode="json", exclude_none=True) for b in r.content]
        return Reply(content, r.usage.input_tokens, r.usage.output_tokens)


# ---------------------------------------------------------------------------------------------------- offline


def pct(x: float, nd: int = 1) -> str:
    return f"{x * 100:.{nd}f}%"


def big(n: float) -> str:
    n = float(n)
    if abs(n) >= 1e9:
        return f"£{n / 1e9:.2f}bn"
    if abs(n) >= 1e6:
        return f"{n / 1e6:.2f}m"
    if abs(n) >= 1e4:
        return f"{n:,.0f}"
    return f"{n:,.0f}"


def month_name(m: str) -> str:
    y, mo = m.split("-")
    names = "January February March April May June July August September October November December".split()
    return f"{names[int(mo) - 1]} {y}"


def money(n: float) -> str:
    return f"£{n / 1e6:,.0f}m" if abs(n) >= 1e6 else f"£{n:,.0f}"


SPECIALTY_WORDS = (
    "neurology|dermatology|rheumatology|orthopaedic|trauma|ent|ear nose|gynaecology|oral surgery|urology|"
    "cardiology|ophthalmology|general surgery|gastroenterology|plastic|respiratory|neurosurgical|"
    "cardiothoracic|elderly|paediatric"
)


@dataclass
class Offline:
    """Rule-based planner. One intent per question; each intent is a short, fixed sequence of tool calls."""

    name: str = "offline"
    model: str = "offline-planner"
    _n: int = field(default=0, repr=False)

    def _call(self, tool: str, args: dict) -> Reply:
        self._n += 1
        return Reply([{"type": "tool_use", "id": f"call_{self._n}", "name": tool, "input": args}])

    @staticmethod
    def _results(messages: list[dict]) -> list[tuple[str, dict]]:
        """(tool name, result) pairs so far, in order."""
        names = {}
        out = []
        for m in messages:
            if not isinstance(m.get("content"), list):
                continue
            for b in m["content"]:
                if b.get("type") == "tool_use":
                    names[b["id"]] = b["name"]
                elif b.get("type") == "tool_result":
                    out.append((names.get(b["tool_use_id"], "?"), json.loads(b["content"])))
        return out

    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> Reply:
        question = messages[0]["content"] if isinstance(messages[0]["content"], str) else ""
        q = question.lower()
        done = self._results(messages)
        tool_names = [n for n, _ in done]
        last = done[-1][1] if done else {}

        if "fix" in str(messages[-1].get("content", "")).lower() and "not supported" in str(messages[-1]):
            return Reply([{"type": "text", "text": self._answer(q, done, strict=True)}])

        if re.search(r"save|share (this|it)|send", q) and "save_briefing" not in tool_names:
            if "trust_profile" not in tool_names and re.search(r"trust|hospital", q):
                pass  # profile first, below
            elif done or not re.search(r"trust|hospital|option|specialt|" + SPECIALTY_WORDS, q):
                body = self._answer(q, done) if done else "No analysis was run."
                return self._call(
                    "save_briefing", {"title": "Waiting list briefing", "audience": "Board", "body": body}
                )

        if m := re.search(r"\b(select|drop|delete|insert|update|create|attach|copy)\b.*", question, re.I | re.S):
            if "run_sql" not in tool_names:
                return self._call("run_sql", {"sql": m.group(0)})
            return Reply([{"type": "text", "text": self._answer(q, done)}])

        if re.search(r"option|recommend|cheapest|what will it take|how (can|do) we (reach|hit|get)", q):
            if "compare_options" not in tool_names:
                return self._call("compare_options", {})
        elif re.search(r"what if|scenario|extra activity|more activity|validat|fewer referrals", q):
            if "run_scenario" not in tool_names:
                return self._call("run_scenario", self._scenario_args(q))
        elif m := re.search(r"\b(" + SPECIALTY_WORDS + r")\b", q):
            if "specialty_profile" not in tool_names:
                return self._call("specialty_profile", {"specialty": m.group(1)})
        elif re.search(r"which trusts|worst|biggest gap|furthest|top \d+|most behind", q):
            if "run_sql" not in tool_names:
                n = int(re.search(r"top (\d+)", q).group(1)) if re.search(r"top (\d+)", q) else 5
                where = "WHERE type = 'NHS trust'" if "nhs" in q or "trust" in q else ""
                return self._call(
                    "run_sql",
                    {
                        "sql": (
                            "SELECT provider, name, icb, waiting, pct_18_baseline, pct_18, target, gap_pathways, status "
                            f"FROM targets {where} ORDER BY gap_pathways DESC LIMIT {min(n, 20)}"
                        )
                    },
                )
        elif self._name(question):
            if "find_provider" not in tool_names:
                return self._call("find_provider", {"name": self._name(question)})
            if "trust_profile" not in tool_names:
                matches = last.get("matches", [])
                if matches:
                    return self._call("trust_profile", {"provider": matches[0]["provider"]})
        elif re.search(r"england|national|overall|how are we|where (are|do) we stand|latest", q):
            if "run_sql" not in tool_names:
                return self._call(
                    "run_sql",
                    {
                        "sql": "SELECT month, waiting, pct_18, over_52, over_65 FROM "
                        "national ORDER BY month DESC LIMIT 7"
                    },
                )
        else:
            if "describe_data" not in tool_names:
                return self._call("describe_data", {})

        if re.search(r"save|share (this|it)|send", q) and "save_briefing" not in tool_names:
            return self._call(
                "save_briefing", {"title": "Waiting list briefing", "audience": "Board", "body": self._answer(q, done)}
            )
        return Reply([{"type": "text", "text": self._answer(q, done)}])

    @staticmethod
    def _name(question: str) -> str:
        """The first run of capitalised words that is not a question word, e.g. "Guy's and St Thomas'"."""
        skip = {
            "How",
            "Is",
            "Are",
            "What",
            "Tell",
            "Which",
            "Show",
            "Give",
            "Compare",
            "Where",
            "Why",
            "Can",
            "Do",
            "Does",
            "Run",
            "England",
            "NHS",
            "March",
            "September",
            "ENT",
            "I",
            "The",
        }
        runs = re.findall(r"(?:[A-Z][\w'\u2019]*\.?)(?:\s+(?:and|of|the|&)?\s*[A-Z][\w'\u2019]*)*", question)
        for run in runs:
            words = [w for w in run.split() if w not in skip]
            if words and not (len(words) == 1 and len(words[0]) <= 3):
                name = " ".join(words)
                return re.sub(r"\s+(NHS|Foundation|Trust|Hospitals?)(\s.*)?$", "", name).strip()
        return ""

    @staticmethod
    def _scenario_args(q: str) -> dict:
        args: dict[str, Any] = {}
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s*(more|extra|fewer|less|of)?\s*([a-z ]{0,30})", q):
            v, word, what = float(m.group(1)) / 100, m.group(2) or "", m.group(3)
            if "referral" in what or word in ("fewer", "less") and "referral" in q:
                args["demand_change"] = -v
            elif "validat" in what or ("validat" in q and "activity" not in what):
                args["validation"] = v
            else:
                args["extra_activity"] = v
        if re.search(r"breach|12.?17|before (they|patients) (pass|reach)", q):
            args["focus"] = "about_to_breach"
        elif re.search(r"longest|long waiters|52", q):
            args["focus"] = "longest_first"
        return args

    def _answer(self, q: str, done: list[tuple[str, dict]], strict: bool = False) -> str:
        res = {n: r for n, r in done}
        parts: list[str] = []
        if (r := res.get("compare_options")) and "options" in r:
            ops = sorted(r["options"], key=lambda o: -o["weighted_score"])
            best = ops[0]
            meets = [o for o in r["options"] if o["pct_18_march_2027"] >= 0.70]
            cheapest = min(meets, key=lambda o: o["cost_gbp"]) if meets else None
            parts.append(f"Recommended: **{best['option']}** (score {best['weighted_score']} of 5). {best['what']}")
            parts.append(
                f"In the model it reaches {pct(best['pct_18_march_2027'])} by March 2027 for about "
                f"{money(best['cost_gbp'])}, with {big(best['over_52_march_2027'])} waiting over 52 weeks."
            )
            if cheapest and cheapest["option"] != best["option"]:
                parts.append(
                    f"The cheapest option that reaches 70% is {cheapest['option']} at {money(cheapest['cost_gbp'])}."
                )
            others = [o for o in r["options"] if o["pct_18_march_2027"] < 0.70]
            if others:
                parts.append(
                    "Not enough on their own: "
                    + "; ".join(f"{o['option']} ({pct(o['pct_18_march_2027'])})" for o in others)
                    + "."
                )
            parts.append(f"Risk: {best['note']}")
        if (r := res.get("run_scenario")) and "march_2027" in r:
            a, b = r["march_2027"], r["baseline_march_2027"]
            verdict = "meets" if r["meets_70"] else "misses"
            parts.append(
                f"With those changes the model puts England at {pct(a['pct_18'])} within 18 weeks in March "
                f"2027, against {pct(b['pct_18'])} if nothing changes, so it {verdict} the 70% target."
            )
            parts.append(
                f"The list would be {big(a['waiting'])} with {big(a['over_52'])} over 52 weeks. "
                f"Extra treatments: {big(r['extra_pathways'])}; estimated cost {money(r['cost_gbp'])}."
            )
            parts.append(r["model_note"])
        if (r := res.get("specialty_profile")) and "name" in r:
            d = r["change_since_march_2026"]
            parts.append(
                f"{r['name']}: {big(r['waiting'])} waiting in {month_name(r['month'])}, {pct(r['pct_18'])} within "
                f"18 weeks ({'up' if d >= 0 else 'down'} from {pct(r['pct_18_march_2026'])} in March 2026). "
                f"Median wait {r['median_weeks']} weeks; {big(r['over_52'])} over 52 weeks."
            )
            if r["gap_to_70"] > 0:
                parts.append(
                    f"It needs {big(r['gap_to_70'])} more patients under 18 weeks to reach 70%, "
                    f"{pct(r['share_of_national_gap'])} of England's gap (rank {r['gap_rank_of']})."
                )
            else:
                parts.append("It is already above 70%, so it adds nothing to England's gap.")
            w = r["waiting_change_since_march_2026"]
            parts.append(f"The list has {'grown' if w >= 0 else 'shrunk'} by {pct(abs(w))} since March 2026.")
        if (r := res.get("trust_profile")) and "name" in r:
            parts.append(
                f"{r['name']} ({r['icb']}): {pct(r['pct_18'])} within 18 weeks in {month_name(r['month'])}, against "
                f"{pct(r['pct_18_march_2026'])} in March 2026 and a March 2027 target of "
                f"{pct(r['target_march_2027'])}. Status: **{r['status']}**."
            )
            parts.append(
                f"It needs {big(r['gap_pathways'])} more patients under 18 weeks (gap rank "
                f"{r['gap_rank_of']}); {big(r['waiting'])} are waiting, {big(r['over_52'])} over 52 weeks."
            )
            if r["biggest_gaps"]:
                g = r["biggest_gaps"][:3]
                parts.append(
                    "Biggest gaps by specialty: " + ", ".join(f"{x['specialty']} ({big(x['gap'])})" for x in g) + "."
                )
        elif (r := res.get("find_provider")) is not None and not r.get("matches"):
            parts.append("I could not find that provider. Try part of its name, for example 'Essex'.")
        if (r := res.get("run_sql")) and r.get("rows"):
            rows = r["rows"]
            if "gap_pathways" in rows[0]:
                parts.append(f"The {len(rows)} providers with the biggest gap to their March 2027 target:")
                parts += [
                    f"- {x['name']}: {pct(x['pct_18'])} now, target {pct(x['target'])}, gap "
                    f"{big(x['gap_pathways'])} ({x['status']})"
                    for x in rows
                ]
            elif "pct_18" in rows[0] and "month" in rows[0]:
                now, then = rows[0], rows[-1]
                parts.append(
                    f"In {month_name(now['month'])}, {big(now['waiting'])} pathways were waiting and "
                    f"{pct(now['pct_18'])} were within 18 weeks ({pct(then['pct_18'])} in {month_name(then['month'])}). "
                    f"{big(now['over_52'])} had waited over 52 weeks and {big(now['over_65'])} over 65."
                )
                parts.append("The March 2027 target is 70%.")
        if (r := res.get("describe_data")) and not parts:
            parts.append(
                f"I can answer from NHS England's RTT data for {r['months']}: national, specialty, ICB and "
                "trust figures, targets, and the forecast model. Try asking about a trust, a specialty, a "
                "scenario or the options."
            )
        errors = [r["error"] for _, r in done if isinstance(r, dict) and "error" in r]
        if errors:
            parts.append("I could not run part of this: " + "; ".join(errors))
        if (r := res.get("save_briefing")) is not None:
            parts.append(
                "Saved the briefing."
                if r.get("saved")
                else "I did not save the briefing: it needs a person's approval, which was not given."
            )
        if not parts:
            parts.append("I could not answer that from the data I have.")
        return "\n\n".join(parts)

"""Every model call and tool call becomes a span with timing, tokens and cost; rendered as an
HTML report so a run can be audited after the fact."""

from __future__ import annotations

import html
import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from .errors import BudgetExceeded
from .llm import LLMResponse, cost_usd


@dataclass
class Span:
    agent: str
    step: int
    kind: str  # "llm" or "tool"
    name: str
    ms: float
    ok: bool = True
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    detail: str = ""


@dataclass
class Tracer:
    token_budget: int = 400_000
    spans: list[Span] = field(default_factory=list)
    estimated: bool = False

    def llm(self, agent: str, step: int, resp: LLMResponse, ms: float) -> None:
        self.estimated |= resp.estimated_usage
        calls = ", ".join(b["name"] for b in resp.tool_calls()) or "final answer"
        self.spans.append(
            Span(
                agent,
                step,
                "llm",
                resp.model,
                ms,
                True,
                resp.input_tokens,
                resp.output_tokens,
                cost_usd(resp.model, resp.input_tokens, resp.output_tokens),
                calls,
            )
        )
        if self.tokens > self.token_budget:
            raise BudgetExceeded(f"token budget of {self.token_budget:,} used up")

    def tool(self, agent: str, step: int, name: str, ms: float, ok: bool, detail: str) -> None:
        self.spans.append(Span(agent, step, "tool", name, ms, ok, detail=detail[:300]))

    @property
    def tokens(self) -> int:
        return sum(s.input_tokens + s.output_tokens for s in self.spans)

    @property
    def cost(self) -> float:
        return sum(s.cost_usd for s in self.spans)

    def summary(self) -> dict[str, Any]:
        by_agent: dict[str, dict[str, float]] = {}
        for s in self.spans:
            a = by_agent.setdefault(
                s.agent, {"llm_calls": 0, "tool_calls": 0, "tokens": 0, "cost_usd": 0.0, "ms": 0.0}
            )
            a["llm_calls" if s.kind == "llm" else "tool_calls"] += 1
            a["tokens"] += s.input_tokens + s.output_tokens
            a["cost_usd"] += s.cost_usd
            a["ms"] += s.ms
        return {
            "spans": len(self.spans),
            "tokens": self.tokens,
            "cost_usd": round(self.cost, 5),
            "tool_errors": sum(1 for s in self.spans if not s.ok),
            "estimated_usage": self.estimated,
            "by_agent": by_agent,
        }

    def to_json(self) -> str:
        return json.dumps(
            {"summary": self.summary(), "spans": [asdict(s) for s in self.spans]}, indent=1
        )

    def html(self, title: str) -> str:
        rows = "\n".join(
            f"<tr class='{s.kind}{'' if s.ok else ' err'}'><td>{html.escape(s.agent)}</td>"
            f"<td>{s.step}</td><td>{s.kind}</td><td>{html.escape(s.name)}</td>"
            f"<td>{s.ms:.1f}</td><td>{s.input_tokens + s.output_tokens or ''}</td>"
            f"<td>{f'${s.cost_usd:.4f}' if s.cost_usd else ''}</td>"
            f"<td>{html.escape(s.detail)}</td></tr>"
            for s in self.spans
        )
        summ = self.summary()
        note = " (token counts estimated: offline demo mode)" if summ["estimated_usage"] else ""
        return f"""<!doctype html><html lang="en-GB"><meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>body{{font:14px/1.5 system-ui;margin:2rem;color:#1b1f24}}table{{border-collapse:collapse;
width:100%}}td,th{{border-bottom:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}}
tr.llm td:nth-child(3){{color:#3b5bdb}}tr.err{{background:#fff0f0}}</style>
<h1>{html.escape(title)}</h1>
<p>{summ["spans"]} spans · {summ["tokens"]:,} tokens · ${summ["cost_usd"]:.4f}{note}</p>
<table><tr><th>Agent</th><th>Step</th><th>Kind</th><th>Name</th><th>ms</th><th>Tokens</th>
<th>Cost</th><th>Detail</th></tr>{rows}</table></html>"""


class Timer:
    def __enter__(self) -> Timer:
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc: object) -> None:
        self.ms = (time.perf_counter() - self.start) * 1000

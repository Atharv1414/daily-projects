"""Structured trace of a run: every model call and tool call with latency, tokens and cost."""

from __future__ import annotations

import html
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .llm import cost_usd


@dataclass
class Span:
    step: int
    kind: str  # "llm" or "tool"
    name: str
    started: float
    ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    ok: bool = True
    detail: str = ""


@dataclass
class Trace:
    run_id: str
    model: str
    spans: list[Span] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)

    def llm(self, step: int, ms: float, input_tokens: int, output_tokens: int, stop: str) -> None:
        self.spans.append(
            Span(
                step,
                "llm",
                stop,
                time.time(),
                ms,
                input_tokens,
                output_tokens,
                cost_usd(self.model, input_tokens, output_tokens),
                True,
                stop,
            )
        )

    def tool(self, step: int, name: str, ms: float, ok: bool, detail: str) -> None:
        self.spans.append(Span(step, "tool", name, time.time(), ms, ok=ok, detail=detail[:300]))

    def event(self, kind: str, **data: Any) -> None:
        self.events.append({"kind": kind, **data})

    @property
    def tokens(self) -> tuple[int, int]:
        return (sum(s.input_tokens for s in self.spans), sum(s.output_tokens for s in self.spans))

    @property
    def cost(self) -> float:
        return sum(s.cost_usd for s in self.spans)

    @property
    def tool_ms(self) -> float:
        return sum(s.ms for s in self.spans if s.kind == "tool")

    def to_jsonl(self, path: Path) -> None:
        with path.open("w", encoding="utf-8") as fh:
            for span in self.spans:
                fh.write(json.dumps({"run": self.run_id, **asdict(span)}) + "\n")
            for event in self.events:
                fh.write(json.dumps({"run": self.run_id, **event}, default=str) + "\n")


def html_report(traces: list[tuple[str, Trace]], title: str) -> str:
    """A self-contained HTML page: one table per run, with a summary row."""
    parts = [
        "<!doctype html><html lang='en-GB'><meta charset='utf-8'>",
        f"<title>{html.escape(title)}</title>",
        "<style>body{font:14px system-ui;margin:2rem;color:#1b1f2a}"
        "table{border-collapse:collapse;margin:.5rem 0 2rem}"
        "td,th{border:1px solid #ccd;padding:.25rem .5rem;text-align:left}th{background:#eef}"
        ".bad{color:#a3122a;font-weight:600}.llm{background:#f6f7fb}</style>",
        f"<h1>{html.escape(title)}</h1>",
    ]
    for label, trace in traces:
        tin, tout = trace.tokens
        parts.append(
            f"<h2>{html.escape(label)}</h2><p>{len(trace.spans)} spans · "
            f"{tin:,} in / {tout:,} out tokens · "
            f"${trace.cost:.4f} · tools {trace.tool_ms:,.0f} ms</p>"
            "<table><tr><th>Step</th><th>Kind</th>"
            "<th>Name</th><th>ms</th><th>Tokens in/out</th><th>Detail</th></tr>"
        )
        for s in trace.spans:
            cls = "llm" if s.kind == "llm" else ("" if s.ok else "bad")
            parts.append(
                f"<tr class='{cls}'><td>{s.step}</td><td>{s.kind}</td>"
                f"<td>{html.escape(s.name)}</td>"
                f"<td>{s.ms:,.0f}</td><td>{s.input_tokens}/{s.output_tokens}</td>"
                f"<td>{html.escape(s.detail)}</td></tr>"
            )
        parts.append("</table>")
    return "".join(parts)

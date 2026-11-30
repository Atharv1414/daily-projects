"""Tracing: one span per model call, tool call, guardrail event and approval, with tokens, cost and
latency.
Traces render to a self-contained HTML report."""

from __future__ import annotations

import html
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        payload.update(getattr(record, "fields", {}))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "WARNING") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("freight_invoice_audit")
    root.handlers[:] = [handler]
    root.setLevel(level)


@dataclass
class Span:
    step: int
    kind: str  # llm | tool | guardrail
    name: str
    started: float
    duration_ms: float = 0.0
    status: str = "ok"
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    attrs: dict[str, Any] = field(default_factory=dict)


class Tracer:
    def __init__(self, price_per_mtok: tuple[float, float]) -> None:
        self.price_in, self.price_out = price_per_mtok
        self.spans: list[Span] = []

    def start(self, step: int, kind: str, name: str, **attrs: Any) -> Span:
        span = Span(step, kind, name, time.perf_counter(), attrs=_clean(attrs))
        self.spans.append(span)
        return span

    def end(
        self,
        span: Span,
        status: str = "ok",
        input_tokens: int = 0,
        output_tokens: int = 0,
        **attrs: Any,
    ) -> None:
        span.duration_ms = round((time.perf_counter() - span.started) * 1000, 3)
        span.status = status
        span.input_tokens, span.output_tokens = input_tokens, output_tokens
        span.cost_usd = round(
            input_tokens * self.price_in / 1e6 + output_tokens * self.price_out / 1e6, 6
        )
        span.attrs.update(_clean(attrs))

    def event(self, step: int, kind: str, name: str, status: str, **attrs: Any) -> None:
        self.end(self.start(step, kind, name, **attrs), status=status)

    def summary(self) -> dict[str, Any]:
        llm = [s for s in self.spans if s.kind == "llm"]
        tools = [s for s in self.spans if s.kind == "tool"]
        return {
            "llm_calls": len(llm),
            "tool_calls": len(tools),
            "tool_errors": sum(s.status != "ok" for s in tools),
            "input_tokens": sum(s.input_tokens for s in llm),
            "output_tokens": sum(s.output_tokens for s in llm),
            "cost_usd": round(sum(s.cost_usd for s in llm), 6),
            "latency_ms": round(sum(s.duration_ms for s in self.spans), 2),
            "tools_used": sorted({s.name for s in tools}),
        }

    def to_jsonl(self) -> str:
        return "\n".join(json.dumps(asdict(s), default=str) for s in self.spans)


def _clean(attrs: dict[str, Any]) -> dict[str, Any]:
    return {
        k: (v if isinstance(v, int | float | bool) or v is None else str(v)[:300])
        for k, v in attrs.items()
    }


def html_report(title: str, runs: list[dict[str, Any]], path: Path) -> Path:
    """One table per audited invoice: every span, its status, tokens and timing."""
    sections = []
    for run in runs:
        rows = "".join(
            "<tr "
            f"class='{html.escape(s['status'])}'><td>{s['step']}</td><td>{html.escape(s['kind'])}</td>"
            f"<td>{html.escape(s['name'])}</td><td>{html.escape(s['status'])}</td><td>{s['duration_ms']:.2f}</td>"
            f"<td>{s['input_tokens']}/{s['output_tokens']}</td><td>{html.escape(json.dumps(s['attrs'])[:240])}</td></tr>"
            for s in run["spans"]
        )
        sections.append(
            f"<section><h2>{html.escape(run['file'])}: {html.escape(str(run['decision']))} "
            f"(£{html.escape(str(run['amount']))})</h2><p>{html.escape(json.dumps(run['summary']))}</p>"
            "<table><tr><th>Step</th><th>Kind</th><th>Name</th><th>Status</th><th>ms</th>"
            "<th>Tokens in/out</th><th>Attributes</th></tr>"
            f"{rows}</table></section>"
        )
    page = (
        "<!doctype html><html lang='en-GB'><meta "
        f"charset='utf-8'><title>{html.escape(title)}</title><style>"
        "body{font:14px system-ui;margin:2rem;color:#1b1f24}"
        "table{border-collapse:collapse;width:100%;margin-bottom:2rem}"
        "td,th{border-bottom:1px solid #ddd;padding:4px 6px;text-align:left;vertical-align:top}"
        "tr.error td{background:#fde8e8}tr.blocked td{background:#fff4d6}h2{font-size:16px}</style>"
        f"<h1>{html.escape(title)}</h1>{''.join(sections)}</html>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path

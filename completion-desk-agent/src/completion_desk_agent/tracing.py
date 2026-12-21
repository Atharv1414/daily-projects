"""A record of each step, what it cost and where its data came from. Never the data itself."""

from __future__ import annotations

import html
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .labels import Label


@dataclass(frozen=True)
class Step:
    kind: str  # "model" or "tool"
    name: str
    verdict: str = ""
    sources: tuple[str, ...] = ()
    why: tuple[str, ...] = ()
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    at_ms: float = 0.0


@dataclass
class Trace:
    steps: list[Step] = field(default_factory=list)
    started: float = field(default_factory=time.perf_counter)

    def add(self, kind: str, name: str, label: Label | None = None, **details: object) -> None:
        sources = tuple(sorted(label.sources)) if label else ()
        at = round((time.perf_counter() - self.started) * 1000, 2)
        self.steps.append(Step(kind, name, sources=sources, at_ms=at, **details))

    @property
    def cost_usd(self) -> float:
        return sum(s.cost_usd for s in self.steps)

    def write(self, folder: Path, title: str) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(asdict(s)) for s in self.steps]
        (folder / "trace.jsonl").write_text("\n".join(lines) + "\n")
        (folder / "trace.html").write_text(self.html(title))

    def html(self, title: str) -> str:
        rows = "".join(
            f"<tr class='{html.escape(s.verdict.split()[0] if s.verdict else s.kind)}'>"
            f"<td>{i}</td><td>{html.escape(s.name)}</td><td>{html.escape(s.verdict or s.kind)}</td>"
            f"<td>{html.escape(', '.join(s.sources))}</td><td>{html.escape('; '.join(s.why))}</td>"
            f"<td>{s.tokens_in + s.tokens_out or ''}</td></tr>"
            for i, s in enumerate(self.steps, 1)
        )
        return (
            "<!doctype html><html lang='en-GB'><meta charset='utf-8'>"
            f"<title>{html.escape(title)}</title><style>body{{font:16px/1.5 system-ui;margin:2rem;"
            "max-width:70rem}table{border-collapse:collapse;width:100%}td,th{text-align:left;"
            "padding:.4rem .7rem;border-bottom:1px solid #ccd}.block{background:#fbdcd8}"
            ".held{background:#fdeec4}.done{background:#dcefe0}</style>"
            f"<h1>{html.escape(title)}</h1><p>{len(self.steps)} steps, ${self.cost_usd:.4f}.</p>"
            "<table><tr><th>#</th><th>Step</th><th>Result</th><th>Data came from</th><th>Why</th>"
            f"<th>Tokens</th></tr>{rows}</table></html>"
        )

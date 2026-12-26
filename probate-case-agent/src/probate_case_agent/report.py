"""The journal as a story a person can read."""

from __future__ import annotations

import json

from .journal import Event, Journal


def timeline(journal: Journal, run_id: str) -> list[str]:
    lines: list[str] = []
    day = ""
    epoch_cost = 0.0
    for e in journal.events(run_id):
        text = _describe(e)
        epoch_cost += e.body.get("cost_usd", 0.0)
        if text is None:
            continue
        lines.append(f"{e.day if e.day != day else '':<12}{text}")
        day = e.day
    lines.append(f"{'':<12}model cost about ${epoch_cost:.4f}")
    return lines


def _describe(e: Event) -> str | None:
    match e.kind:
        case "intent":
            return f"  about to   {e.body['tool']}" + (" (again)" if e.body.get("again") else "")
        case "in_doubt":
            p = e.body["payment"]
            return f"  IN DOUBT   asking whether £{p['pounds']:,} to {p['to']} went out"
        case "answer":
            return f"  answered   {e.body['facts'][0]['answer']}"
        case "done" if e.body["tool"] in ("case_status", "read_letters"):
            return None
        case "done":
            mark = "refused " if e.body["refused"] else "done    "
            return f"  {mark}   {e.body['tool']}: {_short(e.body['text'])}"
        case "stopped":
            return f"  stopped    {e.body['reason']}"
    return None


def _short(text: str) -> str:
    if text.startswith("{"):
        text = ", ".join(f"{k} {v}" for k, v in json.loads(text).items() if not isinstance(v, dict))
    return text if len(text) <= 90 else text[:87] + "..."

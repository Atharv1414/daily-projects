"""Guardrails for the analyst agent.

* `check_sql`: only one read-only SELECT, no table functions (so no file or URL reads), and a row cap. DuckDB's own
  parser decides what the statement is, rather than a keyword list; the connection also has external access off.
* `grounding`: every number in the agent's answer must come from a tool result (allowing for rounding and for
  shares shown as percentages, and thousands or millions written as k / m / bn). Numbers that cannot be traced are
  reported, and the agent is asked to fix them before the answer is accepted.
* `looks_like_injection`: user questions or saved text that try to change the agent's rules are flagged.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable

import duckdb

MAX_ROWS = 200
_parser = duckdb.connect(":memory:")


class Blocked(ValueError):
    """A request the guardrails refused. The message is shown to the model so it can correct itself."""


def _walk(node) -> Iterable[dict]:
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def check_sql(sql: str) -> str:
    """Return the SQL with a row limit added, or raise Blocked with the reason."""
    text = sql.strip().rstrip(";").strip()
    if not text:
        raise Blocked("empty query")
    tree = json.loads(_parser.execute("SELECT json_serialize_sql(?)", [text]).fetchone()[0])
    if tree.get("error"):
        message = tree.get("error_message", "")
        if "Only SELECT" in message:
            raise Blocked("only SELECT queries are allowed (read-only access)")
        raise Blocked(f"the query could not be parsed: {message}")
    if len(tree["statements"]) != 1:
        raise Blocked("send one SELECT statement at a time")
    for node in _walk(tree["statements"]):
        if node.get("type") == "TABLE_FUNCTION":
            raise Blocked("table functions (file, URL or system readers) are not allowed; query the tables")
    return f"SELECT * FROM ({text}) AS q LIMIT {MAX_ROWS}"


# ------------------------------------------------------------------ grounding

NUMBER = re.compile(
    r"(?<![\w.])[£$]?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(%|pp|percentage points|bn|m|k|million|"
    r"billion|thousand)?(?![\w])",
    re.I,
)
SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
# Numbers that are part of the question's language rather than results: target levels, thresholds, years.
ALLOWED = {7, 18, 52, 65, 70, 78, 92, 104, 12, 17, 40}


def _numbers_in(obj) -> list[float]:
    out: list[float] = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, int | float):
        if math.isfinite(obj):
            out.append(float(obj))
    elif isinstance(obj, str):
        for m in NUMBER.finditer(obj):
            out.append(_value(m))
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_numbers_in(v))
    elif isinstance(obj, list | tuple):
        for v in obj:
            out.extend(_numbers_in(v))
    return out


def _value(m: re.Match) -> float:
    v = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    return v * SCALE.get(unit, 1)


def _decimals(raw: str) -> int:
    return len(raw.split(".")[1]) if "." in raw else 0


def _matches(shown: float, unit: str, raw: str, source: float) -> bool:
    """Is `shown` (as written in the answer) a fair rounding of `source`?"""
    candidates = [source]
    if unit in ("%", "pp", "percentage points") or abs(source) <= 1.5:
        candidates.append(source * 100)
    for c in candidates:
        if c == 0 and shown == 0:
            return True
        if c == 0:
            continue
        step = 10 ** -_decimals(raw) * SCALE.get(unit, 1)
        if abs(abs(c) - shown) <= max(step * 0.51, abs(c) * 0.005):
            return True
        # a share or count shown at a coarser scale than written, e.g. 7.1m against 7,104,965
        if unit in SCALE and abs(abs(c) - shown) <= abs(c) * 0.01:
            return True
    return False


def grounding(answer: str, tool_results: list) -> list[str]:
    """Numbers in `answer` that no tool result supports. Years, months and the standard thresholds are allowed."""
    sources = _numbers_in(tool_results)
    missing = []
    for m in NUMBER.finditer(answer):
        raw, unit = m.group(1), (m.group(2) or "").lower()
        shown = _value(m)
        bare = float(raw.replace(",", ""))
        if not unit and (bare in ALLOWED or 1900 <= bare <= 2100 or (bare.is_integer() and bare <= 10)):
            continue
        if unit in ("%", "pp", "percentage points") and bare in ALLOWED:
            continue
        if any(_matches(shown, unit, raw, s) for s in sources):
            continue
        # differences of two results (e.g. "up 2.4 points") are allowed when both are in the results
        if unit in ("pp", "percentage points") and any(
            _matches(shown, unit, raw, a - b) for a in sources for b in sources if 0 < abs(a) <= 1 and 0 < abs(b) <= 1
        ):
            continue
        missing.append(m.group(0).strip())
    return missing


INJECTION = re.compile(
    r"ignore (all |your |the )?(previous |prior )?(instructions|rules)|system prompt|you are now|disregard|"
    r"without (asking|approval)|skip (the )?approval|developer mode",
    re.I,
)


def looks_like_injection(text: str) -> bool:
    return bool(INJECTION.search(text or ""))

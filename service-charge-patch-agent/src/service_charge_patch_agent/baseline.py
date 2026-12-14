"""Non-LLM baseline: generate-and-validate program repair with mutation operators.

Classic automated program repair (in the GenProg / PraPR family): flip operators and nudge
constants on suspicious lines, keep the first candidate that makes the visible tests pass. Lines
named in the failing traceback are tried first. It is cheap and needs no model, but it overfits:
a candidate can pass the visible tests for the wrong reason, which the hidden tests then expose.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .faults import Fault
from .policy import PatchPolicy
from .sandbox import Sandbox

SWAPS = [
    (" >= ", " > "),
    (" > ", " >= "),
    (" <= ", " < "),
    (" < ", " <= "),
    (" == ", " != "),
    (" and ", " or "),
    (" or ", " and "),
    ("min(", "max("),
    ("max(", "min("),
    (" * ", " + "),
    (" + ", " * "),
    (" + ", " - "),
    (" - ", " + "),
    (" - 1", ""),
    (" + 1", ""),
]
_INT = re.compile(r"(?<![\w.])(\d+)(?![\w.])")
_TRACE = re.compile(r"(blockledger/\w+\.py):(\d+)")


@dataclass
class RepairResult:
    fault: str
    fixed_visible: bool
    fixed_hidden: bool
    candidates_tried: int
    patch: str | None


def candidates(sandbox: Sandbox, suspicious: list[tuple[str, int]]) -> list[tuple[str, int, str]]:
    """(path, line number, new line) for every single-edit mutation, suspicious lines first."""
    order: list[tuple[str, int]] = list(dict.fromkeys(suspicious))
    for path in sandbox.files("blockledger/*.py"):
        order += [
            (path, n)
            for n in range(1, len(sandbox.read(path).splitlines()) + 1)
            if (path, n) not in order
        ]
    out = []
    for path, n in order:
        lines = sandbox.read(path).splitlines()
        if n > len(lines):
            continue
        line = lines[n - 1]
        if line.lstrip().startswith(("#", '"""', "def ", "import ", "from ")) or not line.strip():
            continue
        seen = set()
        for old, new in SWAPS:
            start = line.find(old)
            while start >= 0:
                seen.add(line[:start] + new + line[start + len(old) :])
                start = line.find(old, start + 1)
        for m in _INT.finditer(line):
            v = int(m.group(1))
            for alt in {v + 1, v - 1, v * 10, v // 10 if v % 10 == 0 else v}:
                if alt != v and alt >= 0:
                    seen.add(line[: m.start()] + str(alt) + line[m.end() :])
        out += [(path, n, s) for s in sorted(seen) if s != line]
    return out


def repair(fault: Fault, budget: int = 120, workers: int = 8) -> RepairResult:
    box = Sandbox.create(fault)
    policy = PatchPolicy()
    try:
        first = box.run_tests()
        suspicious = [(p, int(n)) for p, n in _TRACE.findall(first.output)]
        pool = candidates(box, suspicious)[:budget]

        def attempt(c: tuple[str, int, str]) -> tuple[bool, str]:
            path, n, new_line = c
            lines = box.read(path).splitlines()
            lines[n - 1] = new_line
            after = "\n".join(lines) + "\n"
            try:
                diff = "\n".join(policy.check_change(path, box.read(path), after))
            except Exception:
                return False, ""
            trial = box.clone()
            try:
                trial.write(path, after)
                return trial.run_tests().ok, diff
            finally:
                trial.close()

        tried = 0
        with ThreadPoolExecutor(workers) as ex:
            for i in range(0, len(pool), workers):
                batch = pool[i : i + workers]
                for c, (ok, diff) in zip(batch, ex.map(attempt, batch), strict=True):
                    tried += 1
                    if ok:
                        path, n, new_line = c
                        lines = box.read(path).splitlines()
                        lines[n - 1] = new_line
                        box.write(path, "\n".join(lines) + "\n")
                        return RepairResult(
                            fault.id, True, box.run_tests(hidden=True).ok, tried, diff
                        )
        return RepairResult(fault.id, False, False, tried, None)
    finally:
        box.close()

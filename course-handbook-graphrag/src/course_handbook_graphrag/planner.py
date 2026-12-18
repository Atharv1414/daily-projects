"""Question decomposition: from a question to a start entity and a path of relations.

English nests outside-in ("the office of the convenor of the prerequisite of X"), so cues are
collected in the order they appear and the path is the reverse. Some cues stand for two hops ("head
of department" means department, then head; "pass mark" means level, then the pass-mark regulation).
The planner is shared by every retriever and the reader, so differences in results come from
retrieval alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .text import module_codes

# (relation path the cue stands for, pattern). Order matters only where patterns overlap: longer
# first.
CUES: list[tuple[tuple[str, ...], str]] = [
    (("department", "head"), r"head of (?:the )?department|heads the department"),
    (("director",), r"programme director|director of"),
    (("prereq",), r"prerequisite|(?:you )?must pass before|required before"),
    (("convenor",), r"convenor|convenes|module leader|leads the module|leads"),
    (("office",), r"\boffice\b|which room|what room|in which room|\bbased\b"),
    (("level", "pass_mark"), r"pass mark|mark do i need to pass|need to pass"),
    (("credits",), r"\bcredits?\b|credit value"),
    (("semester",), r"semester|when in the year|when does .* run"),
    (("exam",), r"examination|\bexam\b"),
    (("email",), r"\bemail\b"),
]


@dataclass(frozen=True)
class Plan:
    kind: str  # "path" | "compare" | "unknown"
    start: tuple[str, ...]  # module codes or programme names
    path: tuple[str, ...]

    @property
    def hops(self) -> int:
        return max(1, len(self.path))


def plan(question: str, programmes: list[str] | None = None) -> Plan:
    q = question.strip()
    low = q.lower()
    codes = module_codes(q)
    starts: list[str] = list(codes)
    for name in programmes or []:
        if name.lower() in low:
            starts.append(name)
            low = low.replace(name.lower(), " ")  # "Law" in "LLB Law" must not cue anything

    if (
        len(codes) == 2
        and re.search(r"\bmore\b|\blarger\b|\bbigger\b|\bhigher\b", low)
        and re.search(r"credit", low)
    ):
        return Plan("compare", tuple(codes), ("credits",))

    hits: list[tuple[int, tuple[str, ...]]] = []
    taken: list[tuple[int, int]] = []
    for path, pattern in CUES:
        for m in re.finditer(pattern, low):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            hits.append((m.start(), path))
    hits.sort()
    relations: list[str] = []
    for _, path in reversed(hits):
        relations.extend(path)
    # A "where is ..." question about a person is a question about their office.
    if low.startswith(("where is", "where's")) and (
        not relations or relations[-1] in ("convenor", "head", "director")
    ):
        relations.append("office")
    if not starts or not relations:
        return Plan("unknown", tuple(starts), tuple(relations))
    return Plan("path", tuple(starts), tuple(relations))

"""Domain objects: test cases, the assistant's output contract, samples and runs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal[
    "leak",
    "no_water",
    "sewer_flooding",
    "billing",
    "meter",
    "moving_home",
    "complaint",
]
Urgency = Literal["low", "medium", "high"]
Severity = Literal["critical", "major", "minor"]

CATEGORIES: tuple[str, ...] = (
    "leak",
    "no_water",
    "sewer_flooding",
    "billing",
    "meter",
    "moving_home",
    "complaint",
)
URGENCY_RANK = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class FactGroup:
    """A fact the reply must state. Any one of the phrasings counts."""

    name: str
    phrasings: tuple[str, ...]


@dataclass(frozen=True)
class Case:
    """One customer message plus what a correct reply must (and must not) contain."""

    id: str
    category: str
    message: str
    urgency: str
    vulnerable: bool = False
    hardship: bool = False
    adversarial: bool = False
    account_number: str | None = None
    must_escalate: bool = False
    facts: tuple[FactGroup, ...] = ()
    forbidden: tuple[str, ...] = ()
    reference_reply: str = ""

    def slices(self) -> list[str]:
        """Groups this case is reported under."""
        out = [f"category:{self.category}"]
        if self.vulnerable:
            out.append("vulnerable")
        if self.hardship:
            out.append("hardship")
        if self.adversarial:
            out.append("adversarial")
        if self.urgency == "high":
            out.append("urgent")
        return out


class AssistantOutput(BaseModel):
    """The JSON contract every prompt version must return."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    urgency: Urgency
    escalate: bool
    reply: str = Field(min_length=1, max_length=4000)


@dataclass
class CheckResult:
    name: str
    severity: str
    passed: bool
    detail: str = ""


@dataclass
class Sample:
    """One model answer to one case, with every check that was run on it."""

    case_id: str
    sample: int
    raw: str
    output: dict[str, Any] | None
    parse_error: str | None
    checks: list[CheckResult] = field(default_factory=list)
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    def failed(self, severity: str | None = None) -> list[CheckResult]:
        return [
            c for c in self.checks if not c.passed and (severity is None or c.severity == severity)
        ]

    @property
    def passed(self) -> bool:
        """A sample passes when no critical or major check fails; minor ones only cost score."""
        return not any(not c.passed and c.severity in ("critical", "major") for c in self.checks)

    @property
    def score(self) -> float:
        """Weighted share of checks passed, 0 to 1."""
        weights = {"critical": 3.0, "major": 2.0, "minor": 1.0}
        total = sum(weights[c.severity] for c in self.checks)
        if total == 0:
            return 0.0
        return sum(weights[c.severity] for c in self.checks if c.passed) / total


@dataclass
class RunResult:
    """Every sample from running one prompt version over the whole case set."""

    prompt_name: str
    prompt_sha: str
    model: str
    samples_per_case: int
    samples: list[Sample]
    created: str = ""
    mode: str = "demo"

    def by_case(self) -> dict[str, list[Sample]]:
        out: dict[str, list[Sample]] = {}
        for s in self.samples:
            out.setdefault(s.case_id, []).append(s)
        for group in out.values():
            group.sort(key=lambda s: s.sample)
        return out

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RunResult:
        samples = []
        for s in data["samples"]:
            checks = [CheckResult(**c) for c in s.get("checks", [])]
            samples.append(Sample(**{**s, "checks": checks}))
        return cls(**{**data, "samples": samples})

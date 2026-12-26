"""The case file, and what is known so far.

Nothing here is stored on its own. `CaseState` is worked out by replaying the facts in the journal,
so what the agent believes and what is written down cannot differ.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .tax import TaxSum, Will, inheritance_tax


@dataclass(frozen=True)
class Holding:
    """Something to value: an account, a policy, a house. Or a debt."""

    code: str
    description: str
    institution: str
    kind: str = "asset"  # asset, home or debt


@dataclass(frozen=True)
class CaseFile:
    case_id: str
    deceased: str
    died: date
    executor: str
    holdings: tuple[Holding, ...]
    will: Will

    def holding(self, code: str) -> Holding | None:
        return next((h for h in self.holdings if h.code == code), None)

    @property
    def institutions(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(h.institution for h in self.holdings))

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "deceased": self.deceased,
            "died": self.died.isoformat(),
            "executor": self.executor,
            "holdings": [dict(h.__dict__) for h in self.holdings],
            "will": dict(self.will.__dict__),
        }


@dataclass
class CaseState:
    case: CaseFile
    valuations: dict[str, dict[str, Any]] = field(default_factory=dict)
    # institution -> days on which we wrote to it
    written: dict[str, list[str]] = field(default_factory=dict)
    read_letters: set[str] = field(default_factory=set)
    concerns: list[dict[str, str]] = field(default_factory=list)
    questions: dict[str, dict[str, Any]] = field(default_factory=dict)
    paid: dict[str, Any] | None = None
    application: str | None = None

    @classmethod
    def replay(cls, case: CaseFile, facts: Iterable[dict[str, Any]]) -> CaseState:
        state = cls(case)
        for fact in facts:
            state.apply(fact)
        return state

    def apply(self, fact: dict[str, Any]) -> None:
        match fact["fact"]:
            case "valued":
                self.valuations[fact["code"]] = {
                    "pounds": fact["pounds"],
                    "letter": fact["letter"],
                }
            case "wrote":
                self.written.setdefault(fact["to"], []).append(fact["day"])
            case "read":
                self.read_letters.add(fact["letter"])
            case "concern":
                self.concerns.append({"letter": fact["letter"], "reason": fact["reason"]})
            case "asked":
                self.questions[fact["id"]] = {**fact["question"], "answer": None}
            case "answered":
                self.questions[fact["id"]]["answer"] = fact["answer"]
            case "paid":
                self.paid = {"pounds": fact["pounds"], "to": fact["to"]}
            case "applied":
                self.application = fact["receipt"]
            case other:
                raise ValueError(f"unknown fact {other!r}")

    # --- answers worked out from the facts ----------------------------------------------

    @property
    def missing(self) -> list[str]:
        return [h.code for h in self.case.holdings if h.code not in self.valuations]

    def tax(self) -> TaxSum | None:
        """The tax, once everything has a value."""
        if self.missing:
            return None

        def total(*kinds: str) -> int:
            wanted = [h.code for h in self.case.holdings if h.kind in kinds]
            return sum(self.valuations[code]["pounds"] for code in wanted)

        return inheritance_tax(total("asset", "home"), total("home"), total("debt"), self.case.will)

    def approval_for(self, action: str) -> str:
        """none, waiting, approved, refused, or stale if the figures have moved since."""
        asked = [
            q for q in self.questions.values() if q["kind"] == "approval" and q["action"] == action
        ]
        if not asked:
            return "none"
        latest = asked[-1]
        tax = self.tax()
        if tax is None or latest["figures"] != tax.as_dict():
            return "stale"
        return {None: "waiting", "yes": "approved"}.get(latest["answer"], "refused")

    def as_dict(self, today: date) -> dict[str, Any]:
        tax = self.tax()
        return {
            "today": today.isoformat(),
            "valued": self.valuations,
            "still_to_value": self.missing,
            "written_to": self.written,
            "concerns": self.concerns,
            "tax": tax.as_dict() if tax else None,
            "approvals": {a: self.approval_for(a) for a in ("pay_tax", "submit_application")},
            "tax_paid": self.paid,
            "application": self.application,
        }

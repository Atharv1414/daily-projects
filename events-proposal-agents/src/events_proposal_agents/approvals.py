"""Human-in-the-loop approval for side-effecting or out-of-authority actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ApprovalRequest:
    action: str  # "provisional_hold" or "discount"
    summary: str
    detail: dict


class Approver(Protocol):
    def decide(self, request: ApprovalRequest) -> tuple[bool, str]: ...


@dataclass
class PolicyApprover:
    """Stands in for the revenue manager in demos and evals: approves holds, approves discounts
    up to `max_discount`, refuses the rest. Records every decision."""

    approve_holds: bool = True
    max_discount: int = 15
    log: list[tuple[ApprovalRequest, bool, str]] = field(default_factory=list)

    def decide(self, request: ApprovalRequest) -> tuple[bool, str]:
        if request.action == "provisional_hold":
            ok, why = self.approve_holds, "holds approved" if self.approve_holds else "holds paused"
        elif request.action == "discount":
            pct = int(request.detail.get("percent", 0))
            ok = pct <= self.max_discount
            why = f"revenue manager {'approved' if ok else 'declined'} {pct}%"
        else:
            ok, why = False, "unknown action"
        self.log.append((request, ok, why))
        return ok, why


class ConsoleApprover:
    """Asks a person at the terminal (used by `events-desk run --ask`)."""

    def decide(self, request: ApprovalRequest) -> tuple[bool, str]:
        answer = input(f"\nAPPROVAL NEEDED: {request.summary}\nApprove? [y/N] ").strip().lower()
        return answer in {"y", "yes"}, "approved at console" if answer in {
            "y",
            "yes",
        } else "declined"

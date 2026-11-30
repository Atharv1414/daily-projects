"""Human-in-the-loop: every payment or dispute needs a person's yes; large payments need two."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ApprovalRequest:
    action: str
    invoice_number: str
    summary: str
    approvals_needed: int = 1


class ApprovalGate(Protocol):
    def request(self, req: ApprovalRequest) -> list[str]:
        """Returns the names of the people who approved (empty list = declined)."""


@dataclass
class ScriptedApprovals:
    """For tests and the demo: approve as named people, or decline specific actions."""

    approvers: tuple[str, ...] = ("demo-approver-1", "demo-approver-2")
    decline_actions: set[str] = field(default_factory=set)
    seen: list[ApprovalRequest] = field(default_factory=list)

    def request(self, req: ApprovalRequest) -> list[str]:
        self.seen.append(req)
        if req.action in self.decline_actions:
            return []
        return list(self.approvers[: req.approvals_needed])


@dataclass
class ConsoleApprovals:
    """Asks at the terminal. Each approver types their own name; a blank answer declines."""

    ask: Callable[[str], str] = input

    def request(self, req: ApprovalRequest) -> list[str]:
        print(f"\n[approval needed] {req.action} {req.invoice_number}\n{req.summary}")
        names: list[str] = []
        for i in range(req.approvals_needed):
            name = self.ask(f"Approver {i + 1} name (blank to decline): ").strip()
            if not name or name in names:
                return []
            names.append(name)
        return names

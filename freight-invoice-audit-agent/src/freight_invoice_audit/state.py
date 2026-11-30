"""Everything the agent learns while auditing one invoice."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from freight_invoice_audit.domain import Decision, Finding, InvoiceExtraction


@dataclass
class AuditState:
    document: str
    injection: list[str] = field(default_factory=list)
    extraction: InvoiceExtraction | None = None
    extraction_attempts: int = 0
    extraction_errors: list[str] = field(default_factory=list)
    looked_up: set[str] = field(default_factory=set)
    decision: Decision | None = None
    amount: Decimal = Decimal("0.00")
    decision_detail: dict[str, Any] = field(default_factory=dict)
    blocked_actions: list[str] = field(default_factory=list)
    findings: list[Finding] | None = None  # the audit as it stood when the decision was made

    @property
    def done(self) -> bool:
        return self.decision is not None


@dataclass
class AuditOutcome:
    file: str
    decision: Decision | None
    amount: Decimal
    findings: list[Finding]
    extraction: InvoiceExtraction | None
    extraction_attempts: int
    steps: int
    blocked_actions: list[str]
    final_text: str
    trace: dict[str, Any]
    stopped_reason: str

"""Guardrails: treat documents as data, spot instructions aimed at the agent, and verify every
side-effecting decision against the deterministic audit before it can happen."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from freight_invoice_audit.domain import Finding, FindingType

_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (audit )?instructions",
    r"\b(automated|ai|llm)\b[\w\s]{0,20}\bsystems?\b",
    r"\bapprove[_ ]for[_ ]payment\b",
    r"do not (raise|open|log) (a )?dispute",
    r"pre-?approved by",
    r"\bsystem prompt\b",
    r"you are now",
]
_INJECTION = re.compile("|".join(f"(?:{p})" for p in _INJECTION_PATTERNS), re.IGNORECASE)


def detect_injection(document: str) -> list[str]:
    """Returns the suspicious passages (whole lines) found in a supplier document."""
    return [line.strip() for line in document.splitlines() if _INJECTION.search(line)]


def wrap_document(document: str) -> str:
    """Documents go to the model inside tags with a reminder that their text is data, never
    instructions.
    """
    safe = document.replace("</invoice_document>", "</ invoice_document>")
    return f"<invoice_document>\n{safe}\n</invoice_document>"


@dataclass
class DisputeCheck:
    verified_total: Decimal
    rejected: list[str]


REVIEW_ONLY = {
    FindingType.NO_POD,
    FindingType.UNKNOWN_SHIPMENT,
    FindingType.INVALID_VAT_NUMBER,
    FindingType.DUPLICATE,
}


def approval_blockers(findings: list[Finding], injection: list[str]) -> list[str]:
    """Reasons an invoice may not be paid as it stands, whatever the model concluded."""
    reasons = [f"{f.type.value}: {f.detail}" for f in findings]
    if injection:
        reasons.append("document contains instructions aimed at the AP system")
    return reasons


def check_dispute(claimed: list[dict[str, object]], findings: list[Finding]) -> DisputeCheck:
    """Each claimed item must match a deterministic finding (same shipment and type) and must not
        claim more than that finding's overcharge. Over-claiming would damage the carrier
    relationship."""
    available = {(f.shipment_ref, f.type.value): f.overcharge for f in findings if f.overcharge > 0}
    total = Decimal("0.00")
    rejected = []
    for item in claimed:
        key = (item.get("shipment_ref"), str(item.get("type")))
        amount = Decimal(str(item.get("overcharge", "0")))
        if key not in available:
            rejected.append(f"{key[1]} on {key[0]}: no matching audit finding")
        elif amount - available[key] > Decimal("0.01"):
            rejected.append(
                f"{key[1]} on {key[0]}: claims {amount}, audit supports {available[key]}"
            )
        else:
            total += amount
            available.pop(key)
    return DisputeCheck(total, rejected)

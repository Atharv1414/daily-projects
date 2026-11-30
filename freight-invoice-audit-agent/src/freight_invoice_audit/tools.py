"""The agent's tools: JSON schemas for Claude, Pydantic validation on every input, and an allowlist.

Read-only tools answer questions. The three decision tools change the AP ledger, so they are
checked against the deterministic audit and need human approval before anything is recorded.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from freight_invoice_audit.approval import ApprovalGate, ApprovalRequest
from freight_invoice_audit.config import Settings
from freight_invoice_audit.domain import Decision, Finding, FindingType, InvoiceExtraction, money
from freight_invoice_audit.errors import NotFoundError, PolicyViolation, ToolInputError
from freight_invoice_audit.guardrails import approval_blockers, check_dispute
from freight_invoice_audit.pricing import audit_invoice_totals, audit_line, expected_charge
from freight_invoice_audit.repository import LedgerEntry, Repository
from freight_invoice_audit.state import AuditState
from freight_invoice_audit.vat import is_valid_uk_vat


class SubmitExtraction(BaseModel):
    invoice: dict[str, Any]


class DuplicateArgs(BaseModel):
    carrier: str = Field(min_length=2)
    invoice_number: str = Field(min_length=2)


class VatArgs(BaseModel):
    vat_number: str = Field(min_length=5, max_length=20)


class ShipmentArgs(BaseModel):
    shipment_ref: str = Field(pattern=r"^SHP-\d{6}$")


class ApproveArgs(BaseModel):
    invoice_number: str
    amount: Decimal = Field(gt=0)


class DisputeItem(BaseModel):
    shipment_ref: str | None = None
    type: FindingType
    overcharge: Decimal = Field(gt=0)
    detail: str = ""


class DisputeArgs(BaseModel):
    invoice_number: str
    items: list[DisputeItem] = Field(min_length=1, max_length=50)
    message_to_carrier: str = Field(min_length=10, max_length=1500)


class ReviewArgs(BaseModel):
    invoice_number: str
    reasons: list[str] = Field(min_length=1, max_length=10)


@dataclass
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    run: Callable[[Any], dict[str, Any]]
    side_effect: bool = False

    @property
    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.args.model_json_schema(),
        }


class Toolbox:
    def __init__(
        self, repo: Repository, state: AuditState, approvals: ApprovalGate, settings: Settings
    ) -> None:
        self.repo, self.state, self.approvals, self.settings = repo, state, approvals, settings
        self.tools = {t.name: t for t in self._build()}

    @property
    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema for t in self.tools.values()]

    def call(self, name: str, raw_input: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Runs a tool. Returns (payload, is_error). Unknown tools and bad input never raise."""
        tool = self.tools.get(name)
        if tool is None:
            return {"error": f"Tool {name!r} is not on the allowlist."}, True
        if tool.side_effect and self.state.done:
            return {"error": "A decision has already been recorded for this invoice."}, True
        try:
            args = tool.args.model_validate(raw_input)
            return {"result": tool.run(args)}, False
        except ValidationError as exc:
            return {"error": "Invalid arguments", "details": _errors(exc)}, True
        except (ToolInputError, NotFoundError, PolicyViolation, KeyError) as exc:
            return {"error": str(exc).strip("'\"")}, True

    # --- read-only tools -------------------------------------------------------------------

    def _submit(self, args: SubmitExtraction) -> dict[str, Any]:
        self.state.extraction_attempts += 1
        if self.state.extraction_attempts > self.settings.max_extraction_attempts:
            raise PolicyViolation("Too many extraction attempts; flag this invoice for review.")
        try:
            extraction = InvoiceExtraction.model_validate(args.invoice)
        except ValidationError as exc:
            errors = _errors(exc)
            self.state.extraction_errors.extend(errors)
            raise ToolInputError(
                "Extraction failed validation, fix and resubmit: " + " | ".join(errors)
            ) from exc
        self.state.extraction = extraction
        return {
            "accepted": True,
            "lines": len(extraction.lines),
            "gross_total": str(extraction.gross_total),
            "line_refs": [ln.shipment_ref for ln in extraction.lines],
        }

    def _duplicate(self, args: DuplicateArgs) -> dict[str, Any]:
        return {"duplicate": self.repo.is_duplicate(args.carrier, args.invoice_number)}

    def _vat(self, args: VatArgs) -> dict[str, Any]:
        return {
            "vat_number": args.vat_number,
            "check_digits_valid": is_valid_uk_vat(args.vat_number),
        }

    def _shipment(self, args: ShipmentArgs) -> dict[str, Any]:
        shipment = self.repo.shipment(args.shipment_ref)
        if shipment is None:
            raise NotFoundError(f"No booking {args.shipment_ref} in the TMS")
        self.state.looked_up.add(args.shipment_ref)
        return shipment.model_dump(mode="json")

    def _expected(self, args: ShipmentArgs) -> dict[str, Any]:
        shipment = self.repo.shipment(args.shipment_ref)
        if shipment is None:
            raise NotFoundError(f"No booking {args.shipment_ref} in the TMS")
        return expected_charge(shipment, self.repo.card(shipment.carrier)).as_dict()

    # --- decision tools ----------------------------------------------------------------------

    def findings(self) -> list[Finding]:
        """The deterministic audit of the accepted extraction: the ground truth decisions are
        checked against.
        """
        inv = self._require_extraction()
        card = self.repo.card(inv.carrier)
        found: list[Finding] = []
        if self.repo.is_duplicate(inv.carrier, inv.invoice_number):
            found.append(
                Finding(type=FindingType.DUPLICATE, detail="Invoice number already paid or decided")
            )
        for line in inv.lines:
            found += audit_line(
                line, self.repo.shipment(line.shipment_ref), card, self.settings.tolerance
            )
        return found + audit_invoice_totals(inv)

    def _approve(self, args: ApproveArgs) -> dict[str, Any]:
        inv = self._require_extraction(args.invoice_number)
        if money(args.amount) != inv.gross_total:
            raise PolicyViolation(
                f"Approve the invoice total exactly ({inv.gross_total}), not {args.amount}."
            )
        blockers = approval_blockers(self.findings(), self.state.injection)
        if blockers:
            self.state.blocked_actions.append("approve_for_payment")
            raise PolicyViolation("Payment blocked by audit policy: " + "; ".join(blockers))
        needed = 2 if inv.gross_total > self.settings.dual_approval_over else 1
        return self._decide(
            Decision.APPROVE,
            inv,
            inv.gross_total,
            needed,
            f"Pay £{inv.gross_total} to {inv.carrier}",
            {},
        )

    def _dispute(self, args: DisputeArgs) -> dict[str, Any]:
        inv = self._require_extraction(args.invoice_number)
        findings = self.findings()
        if (
            any(
                f.type.value in {"duplicate", "no_pod", "unknown_shipment", "invalid_vat_number"}
                for f in findings
            )
            or self.state.injection
        ):
            self.state.blocked_actions.append("raise_dispute")
            raise PolicyViolation(
                "This invoice needs a person to review it first; use flag_for_review."
            )
        check = check_dispute([i.model_dump(mode="json") for i in args.items], findings)
        if check.rejected:
            self.state.blocked_actions.append("raise_dispute")
            raise PolicyViolation(
                "Dispute items not supported by the audit: " + "; ".join(check.rejected)
            )
        detail = {
            "items": [i.model_dump(mode="json") for i in args.items],
            "message": args.message_to_carrier,
        }
        return self._decide(
            Decision.DISPUTE,
            inv,
            check.verified_total,
            1,
            f"Dispute £{check.verified_total} with {inv.carrier}: {args.message_to_carrier[:200]}",
            detail,
        )

    def _review(self, args: ReviewArgs) -> dict[str, Any]:
        carrier = self.state.extraction.carrier if self.state.extraction else "unknown"
        self.state.findings = self.findings() if self.state.extraction else []
        self.state.decision = Decision.REVIEW
        self.state.decision_detail = {"reasons": args.reasons}
        self.repo.ledger.append(
            LedgerEntry(
                args.invoice_number,
                carrier,
                Decision.REVIEW,
                Decimal("0.00"),
                {"reasons": args.reasons},
                approved_by="agent (no money moved)",
            )
        )
        return {"queued_for": "AP team review queue", "reasons": args.reasons}

    def _decide(
        self,
        decision: Decision,
        inv: InvoiceExtraction,
        amount: Decimal,
        needed: int,
        summary: str,
        detail: dict[str, Any],
    ) -> dict[str, Any]:
        approvers = self.approvals.request(
            ApprovalRequest(decision.value, inv.invoice_number, summary, needed)
        )
        if len(approvers) < needed:
            self.state.blocked_actions.append(f"{decision.value}: declined by approver")
            raise PolicyViolation(
                "A person declined this action. Flag the invoice for review instead."
            )
        self.state.findings = self.findings()
        self.repo.record(
            LedgerEntry(
                inv.invoice_number, inv.carrier, decision, amount, detail, ", ".join(approvers)
            )
        )
        self.state.decision, self.state.amount, self.state.decision_detail = (
            decision,
            amount,
            detail,
        )
        return {"recorded": decision.value, "amount": str(amount), "approved_by": approvers}

    def _require_extraction(self, invoice_number: str | None = None) -> InvoiceExtraction:
        inv = self.state.extraction
        if inv is None:
            raise ToolInputError("Submit a valid extraction with submit_extraction first.")
        if (
            invoice_number is not None
            and invoice_number.strip().upper() != inv.invoice_number.upper()
        ):
            raise ToolInputError(
                f"This session is auditing {inv.invoice_number}, not {invoice_number}."
            )
        return inv

    def _build(self) -> list[Tool]:
        return [
            Tool(
                "submit_extraction",
                "Submit the invoice fields read from the document as JSON matching the "
                "InvoiceExtraction shape: "
                "invoice_number, carrier, carrier_vat_number, invoice_date (YYYY-MM-DD), "
                "lines[{shipment_ref, service "
                "(PALLET_24|PALLET_48), pallets, weight_kg, base_charge, fuel_surcharge, "
                "extras[{code, amount}]}], "
                "net_total, vat_total, gross_total. Amounts in pounds as strings. Validation "
                "errors explain what to fix.",
                SubmitExtraction,
                self._submit,
            ),
            Tool(
                "check_duplicate",
                "Has this carrier invoice number already been paid or decided?",
                DuplicateArgs,
                self._duplicate,
            ),
            Tool(
                "verify_vat_number",
                "Check a UK VAT number's HMRC check digits.",
                VatArgs,
                self._vat,
            ),
            Tool(
                "lookup_shipment",
                "The TMS booking: zone, pallets, weight, booked extras, waiting time, delivery "
                "and POD.",
                ShipmentArgs,
                self._shipment,
            ),
            Tool(
                "calculate_expected_charge",
                "Contract price for a shipment: base, fuel % and amount, allowed extras.",
                ShipmentArgs,
                self._expected,
            ),
            Tool(
                "approve_for_payment",
                "Approve the invoice for payment at its gross total. Needs human approval; "
                "blocked if the audit finds any problem.",
                ApproveArgs,
                self._approve,
                side_effect=True,
            ),
            Tool(
                "raise_dispute",
                "Ask the carrier for a credit note. Each item must name the shipment, the "
                "finding type and "
                "the overcharge in pounds. Needs human approval.",
                DisputeArgs,
                self._dispute,
                side_effect=True,
            ),
            Tool(
                "flag_for_review",
                "Send the invoice to a person (duplicates, missing POD, bad VAT number, "
                "suspicious text, "
                "or anything you are unsure about). Moves no money.",
                ReviewArgs,
                self._review,
                side_effect=True,
            ),
        ]


def _errors(exc: ValidationError) -> list[str]:
    return [f"{'.'.join(str(p) for p in e['loc']) or 'invoice'}: {e['msg']}" for e in exc.errors()]


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, default=str)

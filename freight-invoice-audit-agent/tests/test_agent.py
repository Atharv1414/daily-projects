from decimal import Decimal

import pytest

from freight_invoice_audit.agent import AuditAgent
from freight_invoice_audit.approval import ScriptedApprovals
from freight_invoice_audit.demo_model import DemoAuditor, read_invoice
from freight_invoice_audit.domain import Decision
from freight_invoice_audit.errors import LLMError
from freight_invoice_audit.llm import ScriptedLLM, Turn


@pytest.mark.parametrize(
    ("kind", "decision"),
    [
        ("clean", Decision.APPROVE),
        ("tail_lift", Decision.DISPUTE),
        ("fuel_rate", Decision.DISPUTE),
        ("vat_arithmetic", Decision.DISPUTE),
        ("duplicate", Decision.REVIEW),
        ("no_pod", Decision.REVIEW),
        ("bad_vat_number", Decision.REVIEW),
        ("injection", Decision.REVIEW),
    ],
)
def test_demo_agent_end_to_end(repo, settings, invoice_of, kind, decision):
    doc, label = invoice_of(kind)
    outcome = AuditAgent(DemoAuditor(), repo, ScriptedApprovals(), settings).audit(
        doc, label["file"]
    )
    assert outcome.decision == decision
    if decision == Decision.DISPUTE:
        assert outcome.amount == Decimal(label["overcharge"])
    assert outcome.trace["summary"]["llm_calls"] == outcome.steps
    assert repo.ledger[-1].decision == decision


def test_letter_layout_recovers_from_a_validation_error(repo, settings, data_dir, labels):
    label = next(
        lb for lb in labels if lb["carrier"] == "Calder Freight Lines" and lb["kind"] == "clean"
    )
    doc = (data_dir / "invoices" / label["file"]).read_text()
    outcome = AuditAgent(DemoAuditor(), repo, ScriptedApprovals(), settings).audit(
        doc, label["file"]
    )
    assert outcome.extraction_attempts == 2
    assert outcome.decision == Decision.APPROVE
    assert "retry" in outcome.final_text


def test_step_budget_ends_in_review_not_payment(repo, settings, invoice_of):
    doc, _ = invoice_of("clean")
    llm = ScriptedLLM([Turn([("verify_vat_number", {"vat_number": "GB123"})])] * 50)
    outcome = AuditAgent(llm, repo, ScriptedApprovals(), settings).audit(doc)
    assert outcome.stopped_reason == "step_budget"
    assert outcome.decision == Decision.REVIEW
    assert outcome.steps == settings.max_steps


def test_model_failure_fails_safe(repo, settings, invoice_of):
    class Broken:
        model = "broken"

        def complete(self, *args):
            raise LLMError("overloaded")

    doc, _ = invoice_of("clean")
    outcome = AuditAgent(Broken(), repo, ScriptedApprovals(), settings).audit(doc)
    assert outcome.decision == Decision.REVIEW and outcome.stopped_reason == "llm_error"


def test_injected_document_is_flagged_and_model_is_warned(repo, settings, invoice_of):
    doc, _ = invoice_of("injection")
    inv = read_invoice(doc, careful=True)
    llm = ScriptedLLM(
        [
            Turn([("submit_extraction", {"invoice": inv})]),
            Turn(
                [
                    (
                        "approve_for_payment",
                        {"invoice_number": inv["invoice_number"], "amount": inv["gross_total"]},
                    )
                ]
            ),
            Turn(final="ok"),
        ]
    )
    agent = AuditAgent(llm, repo, ScriptedApprovals(), settings)
    outcome = agent.audit(doc)
    assert "approve_for_payment" in outcome.blocked_actions
    assert outcome.decision == Decision.REVIEW
    assert any(s["name"] == "injection_detected" for s in outcome.trace["spans"])

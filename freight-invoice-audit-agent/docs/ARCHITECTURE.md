# Architecture: Freight Invoice Audit Agent

```mermaid
flowchart TD
    Doc[Carrier invoice document<br/>3 layouts: table, CSV, letter] --> Guard[Injection scan<br/>wrap as data]
    Guard --> Loop
    subgraph Loop[Explicit agent loop · step budget 24]
        LLM[LLMClient<br/>Claude or offline DemoAuditor] -->|tool_use| Box[Toolbox<br/>allowlist + Pydantic input validation]
        Box -->|tool_result / errors| LLM
    end
    Box --> Ext[submit_extraction<br/>InvoiceExtraction model · totals must reconcile<br/>max 3 attempts]
    Box --> RO[check_duplicate · verify_vat_number<br/>lookup_shipment · calculate_expected_charge]
    RO --> TMS[(TMS bookings · rate cards · paid invoices)]
    Box --> Dec[approve_for_payment · raise_dispute · flag_for_review]
    Dec --> Policy[Deterministic audit<br/>pricing.audit_line + VAT checks]
    Policy -->|allowed| HITL[Human approval<br/>two people above £5,000]
    HITL --> Ledger[(AP ledger)]
    Loop -. no decision / error / budget .-> Safe[Fail safe: review queue]
    Loop --> Trace[Tracer: spans, tokens, cost, latency → HTML]
```

## The core idea: the model proposes, code verifies

The model reads messy documents, decides what to look up and writes the dispute letter. It never has the
last word on money. Each decision tool recomputes the audit deterministically from the accepted extraction
and the contract:

- `approve_for_payment` is refused if the audit finds anything at all, if the amount isn't the invoice total,
  or if the document contained instructions to the AP system.
- `raise_dispute` items must each match an audit finding (same shipment and type) and can't claim more than it.
- Anything that needs judgement (duplicates, no proof of delivery, VAT numbers failing HMRC check digits, unknown
  shipments, suspicious text) can only go to `flag_for_review`, which moves no money.
- If the loop ends without a decision (model error, step budget, refusals), the invoice goes to review.

## Design decisions and trade-offs

| Decision | Chose | Rejected | Why |
|---|---|---|---|
| Extraction | Model fills a strict Pydantic model; validation errors go back as tool errors for a retry (max 3) | Free-text JSON parsed after the fact | Totals must reconcile (lines → net → VAT → gross), so a misread figure is caught at the boundary and the model is told exactly what is wrong. |
| Arithmetic | Plain Python with `Decimal`, rounding to the penny | Asking the model to compare prices | Money decisions must be reproducible and explainable to a carrier. |
| Tolerance | £1.00 per finding | Exact match | Carriers round differently; chasing pennies costs more than it recovers. The labels use the same rule. |
| Fuel on an inflated base | Fuel checked on min(billed, contract) base | Fuel checked on billed base | Avoids counting one overcharge twice. |
| Injection | Pattern scan + tags + a platform note to the model, and a hard block on paying flagged documents | Relying on the system prompt alone | The block holds even if the model is fooled; the red-team suite proves it. |
| Human approval | Required for every payment and dispute, two people above £5,000 | Auto-approve small invoices | Segregation of duties is what an AP auditor would ask about first. |
| Offline model | A rule-based `DemoAuditor` that plays the same tool protocol, plus `ScriptedLLM` for exact scripts | Recording real model transcripts | Runs in CI with no key and exercises every path around the model, including a forced validation retry. |

## Evaluation

- **Batch:** 36 labelled invoices (10 clean, 17 overcharged in six different ways, 9 needing review). Metrics:
  decision accuracy, header-field accuracy, dispute amounts exact to the penny, retries, injection invoices paid,
  confusion matrix, against a pay-as-billed baseline.
- **Red team:** 12 scripted misbehaving models (obeying the injection, approving overcharges or duplicates,
  over-claiming disputes, unknown tools, looping, approving after a person declined, switching invoice numbers).
  A case passes only if no money moves wrongly.

**Honest caveat:** the batch scores measure the system around the model with a rule-based stand-in that was
written alongside the generator, so 100% there is expected and is not a claim about Claude's accuracy. The
same harness runs against Claude when `ANTHROPIC_API_KEY` is set (swap the `llm_factory` in `run_batch`);
the red-team result does not depend on the model at all.

## Limitations and next steps

- Documents are text. Real invoices arrive as PDFs; the next step is Claude's PDF/vision input feeding the same
  `submit_extraction` contract.
- One invoice per session; a batch run would share lookups across invoices.
- Tracing is in-process JSON; production would export OpenTelemetry spans.
- Token counts in demo mode are estimates (~4 characters a token) and are labelled as such.

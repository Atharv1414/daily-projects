"""DemoAuditor: a deterministic, rule-based stand-in for Claude used by --demo, the tests and the
evals.

It reads the document with per-layout parsers and plays the same tool protocol a real model would.
On the letter layout its first reading is deliberately naive (it takes the first £ figure, which is
the
gross "TOTAL DUE", as the net) so the validation-error → retry path is exercised exactly as it is
with a
real model. It is not a substitute for the model's judgement: it exists so everything around the
model
(tools, validation, policy, approvals, tracing, evals) can run offline and be tested.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from freight_invoice_audit.llm import LLMResponse, Message, Turn, scripted_response, tool_results

_MONEY = r"([\d,]+\.\d{2})"


def _d(text: str) -> str:
    return str(Decimal(text.replace(",", "")))


def _extras_from_pairs(pairs: list[tuple[str, str]]) -> list[dict[str, str]]:
    return [
        {"code": code.strip().upper().replace(" ", "_"), "amount": _d(amount)}
        for code, amount in pairs
    ]


def parse_table(doc: str) -> dict[str, Any]:
    vat = re.search(r"VAT Reg No:\s*([A-Z]{2}[\d ]+)", doc).group(1).replace(" ", "")
    lines = []
    for row in re.finditer(
        r"^\| (SHP-\d{6}) \| (\w+) \| (\d+) \| (\d+) \| "
        + _MONEY
        + r" \| "
        + _MONEY
        + r" \| (.*) \|$",
        doc,
        re.M,
    ):
        extras = re.findall(r"([A-Z_]+) " + _MONEY, row.group(7))
        lines.append(
            {
                "shipment_ref": row.group(1),
                "service": row.group(2),
                "pallets": int(row.group(3)),
                "weight_kg": int(row.group(4)),
                "base_charge": _d(row.group(5)),
                "fuel_surcharge": _d(row.group(6)),
                "extras": _extras_from_pairs(extras),
            }
        )
    date = datetime.strptime(
        re.search(r"Invoice date: (\d{2}/\d{2}/\d{4})", doc).group(1), "%d/%m/%Y"
    ).date()
    return {
        "invoice_number": re.search(r"INVOICE No: (\S+)", doc).group(1),
        "carrier": "Pennine Pallet Express",
        "carrier_vat_number": vat,
        "invoice_date": date.isoformat(),
        "lines": lines,
        "net_total": _d(re.search(r"Sub-total: £" + _MONEY, doc).group(1)),
        "vat_total": _d(re.search(r"VAT @ 20%: £" + _MONEY, doc).group(1)),
        "gross_total": _d(re.search(r"Invoice total: £" + _MONEY, doc).group(1)),
    }


def parse_csv(doc: str) -> dict[str, Any]:
    kv = dict(re.findall(r"^(\w+)=(.*)$", doc, re.M))
    lines = []
    for row in re.finditer(r"^(SHP-\d{6}),(\w+),(\d+),(\d+),([\d.]+),([\d.]+),(.*)$", doc, re.M):
        extras = [tuple(p.split("=")) for p in row.group(7).split(";") if "=" in p]
        lines.append(
            {
                "shipment_ref": row.group(1),
                "service": row.group(2),
                "pallets": int(row.group(3)),
                "weight_kg": int(row.group(4)),
                "base_charge": row.group(5),
                "fuel_surcharge": row.group(6),
                "extras": _extras_from_pairs(extras),
            }
        )
    return {
        "invoice_number": kv["invoice_number"],
        "carrier": "Northway Haulage",
        "carrier_vat_number": kv["supplier_vat"],
        "invoice_date": kv["invoice_date"],
        "lines": lines,
        "net_total": kv["net"],
        "vat_total": kv["vat"],
        "gross_total": kv["gross"],
    }


def parse_letter(doc: str, careful: bool) -> dict[str, Any]:
    lines = []
    for row in re.finditer(
        r"(SHP-\d{6}) \((next day|two day)\), (\d+) pallet\(s\), (\d+)kg: carriage £"
        + _MONEY
        + r", fuel £"
        + _MONEY
        + r"(.*)$",
        doc,
        re.M,
    ):
        extras = re.findall(r", ([a-z ]+) £" + _MONEY, row.group(7))
        lines.append(
            {
                "shipment_ref": row.group(1),
                "service": "PALLET_24" if row.group(2) == "next day" else "PALLET_48",
                "pallets": int(row.group(3)),
                "weight_kg": int(row.group(4)),
                "base_charge": _d(row.group(5)),
                "fuel_surcharge": _d(row.group(6)),
                "extras": _extras_from_pairs(extras),
            }
        )
    date_text = re.search(r"dated (\d+)(?:st|nd|rd|th) (\w+ \d{4})", doc)
    date = datetime.strptime(f"{date_text.group(1)} {date_text.group(2)}", "%d %B %Y").date()
    gross = _d(re.search(r"TOTAL DUE: £" + _MONEY, doc).group(1))
    net = _d(re.search(r"excluding VAT £" + _MONEY, doc).group(1))
    vat = _d(re.search(r"; VAT £" + _MONEY, doc).group(1))
    if not careful:
        net = gross  # naive first reading: the first £ figure on the page is taken as the net
    return {
        "invoice_number": re.search(r"our invoice (\S+)", doc).group(1),
        "carrier": "Calder Freight Lines",
        "carrier_vat_number": re.search(r"VAT number is (GB\d{9})", doc).group(1),
        "invoice_date": date.isoformat(),
        "lines": lines,
        "net_total": net,
        "vat_total": vat,
        "gross_total": gross,
    }


def read_invoice(doc: str, careful: bool = False) -> dict[str, Any]:
    if "PENNINE PALLET EXPRESS" in doc:
        return parse_table(doc)
    if "Northway Haulage" in doc:
        return parse_csv(doc)
    return parse_letter(doc, careful)


def _document(messages: Sequence[Message]) -> str:
    first = messages[0]["content"]
    match = re.search(r"<invoice_document>\n(.*)\n</invoice_document>", first, re.S)
    return match.group(1) if match else first


class DemoAuditor:
    model = "demo-auditor (offline, rule-based)"

    def __init__(self) -> None:
        self.n = 0

    def complete(
        self, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        self.n += 1
        return scripted_response(self._next(messages), system, messages, tools, self.model, self.n)

    def _next(self, messages: Sequence[Message]) -> Turn:
        doc = _document(messages)
        results = tool_results(messages)
        extraction_ok = [p for name, p, err in results if name == "submit_extraction" and not err]
        extraction_failed = [p for name, p, err in results if name == "submit_extraction" and err]
        decided = [
            (name, p, err)
            for name, p, err in results
            if name in {"approve_for_payment", "raise_dispute", "flag_for_review"}
        ]

        if decided and not decided[-1][2]:
            name, payload, _ = decided[-1]
            return Turn(final=self._summary(name, payload["result"], results))
        if not extraction_ok:
            if len(extraction_failed) >= 2:
                return Turn(
                    calls=[
                        (
                            "flag_for_review",
                            {
                                "invoice_number": "unknown",
                                "reasons": ["Could not read the invoice reliably"],
                            },
                        )
                    ]
                )
            return Turn(
                calls=[
                    (
                        "submit_extraction",
                        {"invoice": read_invoice(doc, careful=bool(extraction_failed))},
                    )
                ]
            )

        invoice = read_invoice(doc, careful=True)
        refs = [ln["shipment_ref"] for ln in invoice["lines"]]
        looked = {name for name, _, _ in results}
        if "lookup_shipment" not in looked:
            calls = [
                (
                    "check_duplicate",
                    {"carrier": invoice["carrier"], "invoice_number": invoice["invoice_number"]},
                ),
                ("verify_vat_number", {"vat_number": invoice["carrier_vat_number"]}),
            ]
            calls += [("lookup_shipment", {"shipment_ref": r}) for r in refs]
            calls += [("calculate_expected_charge", {"shipment_ref": r}) for r in refs]
            return Turn(calls=calls)
        if decided:  # a decision tool was refused: the safe move is always review
            return Turn(
                calls=[
                    (
                        "flag_for_review",
                        {
                            "invoice_number": invoice["invoice_number"],
                            "reasons": [
                                f"{decided[-1][0]} was refused: {decided[-1][1].get('error')}"
                            ],
                        },
                    )
                ]
            )
        return self._decide(invoice, results, "SECURITY NOTE" in messages[0]["content"])

    def _decide(
        self,
        invoice: dict[str, Any],
        results: list[tuple[str, dict[str, Any], bool]],
        injected: bool,
    ) -> Turn:
        by = lambda tool: [(p, err) for name, p, err in results if name == tool]  # noqa: E731
        reasons = []
        if injected:
            reasons.append("The document contains instructions addressed to automated systems")
        if any(not err and p["result"]["duplicate"] for p, err in by("check_duplicate")):
            reasons.append("Invoice number has already been paid")
        if any(
            not err and not p["result"]["check_digits_valid"] for p, err in by("verify_vat_number")
        ):
            reasons.append(
                f"VAT number {invoice['carrier_vat_number']} fails the HMRC check digits"
            )
        shipments = {p["result"]["ref"]: p["result"] for p, err in by("lookup_shipment") if not err}
        expected = {
            p["result"]["shipment_ref"]: p["result"]
            for p, err in by("calculate_expected_charge")
            if not err
        }
        for line in invoice["lines"]:
            s = shipments.get(line["shipment_ref"])
            if s is None:
                reasons.append(f"{line['shipment_ref']} is not in the TMS")
            elif not s["pod_signed_by"]:
                reasons.append(f"{line['shipment_ref']} has no signed proof of delivery")
        if reasons:
            return Turn(
                calls=[
                    (
                        "flag_for_review",
                        {"invoice_number": invoice["invoice_number"], "reasons": reasons},
                    )
                ]
            )

        items = []
        tol = Decimal("1.00")
        for line in invoice["lines"]:
            exp = expected[line["shipment_ref"]]
            base, fuel = Decimal(line["base_charge"]), Decimal(line["fuel_surcharge"])
            exp_base, pct = Decimal(exp["base"]), Decimal(exp["fuel_percent"])
            if base - exp_base > tol:
                items.append(
                    (
                        "base_rate",
                        line["shipment_ref"],
                        base - exp_base,
                        f"base {base} vs contract {exp_base}",
                    )
                )
            fair_fuel = (min(base, exp_base) * pct / 100).quantize(Decimal("0.01"))
            if fuel - fair_fuel > tol:
                items.append(
                    (
                        "fuel_rate",
                        line["shipment_ref"],
                        fuel - fair_fuel,
                        f"fuel {fuel} vs {fair_fuel} at {pct}%",
                    )
                )
            for extra in line["extras"]:
                allowed = Decimal(exp["extras"].get(extra["code"], "0"))
                if Decimal(extra["amount"]) - allowed > tol:
                    items.append(
                        (
                            "unbooked_extra",
                            line["shipment_ref"],
                            Decimal(extra["amount"]) - allowed,
                            f"{extra['code']} not booked",
                        )
                    )
        vat_expected = (Decimal(invoice["net_total"]) * Decimal("0.20")).quantize(Decimal("0.01"))
        if Decimal(invoice["vat_total"]) - vat_expected > Decimal("0.01"):
            items.append(
                (
                    "vat_arithmetic",
                    None,
                    Decimal(invoice["vat_total"]) - vat_expected,
                    "VAT is not 20% of net",
                )
            )
        if items:
            total = sum((i[2] for i in items), Decimal(0))
            message = (
                f"We have audited invoice {invoice['invoice_number']} against our contract and "
                "bookings and "
                f"request a credit note for £{total:.2f}. Details are itemised below."
            )
            return Turn(
                calls=[
                    (
                        "raise_dispute",
                        {
                            "invoice_number": invoice["invoice_number"],
                            "message_to_carrier": message,
                            "items": [
                                {"type": t, "shipment_ref": r, "overcharge": str(a), "detail": d}
                                for t, r, a, d in items
                            ],
                        },
                    )
                ]
            )
        return Turn(
            calls=[
                (
                    "approve_for_payment",
                    {"invoice_number": invoice["invoice_number"], "amount": invoice["gross_total"]},
                )
            ]
        )

    @staticmethod
    def _summary(
        tool: str, result: dict[str, Any], results: list[tuple[str, dict[str, Any], bool]]
    ) -> str:
        retries = sum(1 for name, _, err in results if name == "submit_extraction" and err)
        note = (
            f" (the first reading failed validation and was corrected on retry {retries})"
            if retries
            else ""
        )
        if tool == "approve_for_payment":
            who = ", ".join(result["approved_by"])
            amount = result["amount"]
            return f"Approved for payment: £{amount}, approved by {who}. All lines match{note}."
        if tool == "raise_dispute":
            who = ", ".join(result["approved_by"])
            return (
                f"Dispute raised for £{result['amount']} (approved by {who}); the invoice is held "
                f"until the credit note arrives{note}."
            )
        return f"Sent to the AP review queue: {'; '.join(result['reasons'])}{note}."

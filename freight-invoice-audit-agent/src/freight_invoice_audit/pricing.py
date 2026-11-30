"""What a shipment should have cost under the carrier's contract, and how an invoice differs.

This is deliberately plain, deterministic code: the model decides what to look at and what to do,
but never does the arithmetic that decides whether money is owed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from freight_invoice_audit.domain import (
    VAT_RATE,
    Accessorial,
    Finding,
    FindingType,
    InvoiceExtraction,
    InvoiceLine,
    RateCard,
    Shipment,
    money,
)


@dataclass(frozen=True)
class ExpectedCharge:
    shipment_ref: str
    base: Decimal
    fuel_percent: Decimal
    fuel: Decimal
    extras: dict[str, Decimal]

    @property
    def total(self) -> Decimal:
        return money(self.base + self.fuel + sum(self.extras.values(), Decimal(0)))

    def as_dict(self) -> dict[str, object]:
        return {
            "shipment_ref": self.shipment_ref,
            "base": str(self.base),
            "fuel_percent": str(self.fuel_percent),
            "fuel": str(self.fuel),
            "extras": {k: str(v) for k, v in self.extras.items()},
            "total": str(self.total),
        }


def fuel_percent(card: RateCard, on: date) -> Decimal:
    key = f"{on.year:04d}-{on.month:02d}"
    if key not in card.fuel_percent_by_month:
        raise KeyError(f"No fuel surcharge published by {card.carrier} for {key}")
    return card.fuel_percent_by_month[key]


def expected_charge(shipment: Shipment, card: RateCard) -> ExpectedCharge:
    """Contract price: first pallet + extra pallets by zone and service, heavy-pallet surcharge,
        fuel as a percentage of the base for the month of collection, and only booked or evidenced
    extras."""
    first = card.first_pallet[shipment.zone][shipment.service]
    extra = card.extra_pallet[shipment.zone][shipment.service]
    base = first + extra * (shipment.pallets - 1)
    heavy_kg = max(0, shipment.weight_kg - 1000 * shipment.pallets)
    base += card.heavy_per_100kg * ((heavy_kg + 99) // 100)
    base = money(base)
    pct = fuel_percent(card, shipment.booked_on)
    fuel = money(base * pct / 100)
    extras: dict[str, Decimal] = {Accessorial.POD_PAPER: card.accessorials[Accessorial.POD_PAPER]}
    if shipment.tail_lift_booked:
        extras[Accessorial.TAIL_LIFT] = card.accessorials[Accessorial.TAIL_LIFT]
    if shipment.timed_booked:
        extras[Accessorial.TIMED] = card.accessorials[Accessorial.TIMED]
    if shipment.waiting_minutes > 30:
        # Waiting is chargeable per started 15 minutes after a 30-minute free allowance.
        blocks = (shipment.waiting_minutes - 30 + 14) // 15
        extras[Accessorial.WAITING] = card.accessorials[Accessorial.WAITING] * blocks
    return ExpectedCharge(shipment.ref, base, pct, fuel, {str(k): v for k, v in extras.items()})


def audit_line(
    line: InvoiceLine, shipment: Shipment | None, card: RateCard, tolerance: Decimal
) -> list[Finding]:
    if shipment is None:
        return [
            Finding(
                type=FindingType.UNKNOWN_SHIPMENT,
                shipment_ref=line.shipment_ref,
                detail="No booking with this reference in the TMS",
                overcharge=line.total,
            )
        ]
    findings: list[Finding] = []
    if shipment.delivered_on is None or not shipment.pod_signed_by:
        findings.append(
            Finding(
                type=FindingType.NO_POD,
                shipment_ref=line.shipment_ref,
                detail="No signed proof of delivery yet",
            )
        )
    if line.pallets != shipment.pallets or abs(line.weight_kg - shipment.weight_kg) > max(
        25, shipment.weight_kg // 20
    ):
        findings.append(
            Finding(
                type=FindingType.QUANTITY_MISMATCH,
                shipment_ref=line.shipment_ref,
                detail=f"Billed {line.pallets} pallets / {line.weight_kg} kg; "
                f"booked {shipment.pallets} / {shipment.weight_kg} kg",
            )
        )
    expected = expected_charge(shipment, card)
    if line.base_charge - expected.base > tolerance:
        findings.append(
            Finding(
                type=FindingType.BASE_RATE,
                shipment_ref=line.shipment_ref,
                detail=f"Base {line.base_charge} vs contract {expected.base}",
                overcharge=money(line.base_charge - expected.base),
            )
        )
    # Fuel is checked against the contract fuel on the *billed* base, so a base overcharge isn't
    # counted twice.
    fair_fuel = money(min(line.base_charge, expected.base) * expected.fuel_percent / 100)
    if line.fuel_surcharge - fair_fuel > tolerance:
        findings.append(
            Finding(
                type=FindingType.FUEL_RATE,
                shipment_ref=line.shipment_ref,
                detail=f"Fuel {line.fuel_surcharge} vs {fair_fuel} at {expected.fuel_percent}%",
                overcharge=money(line.fuel_surcharge - fair_fuel),
            )
        )
    for extra in line.extras:
        allowed = expected.extras.get(str(extra.code), Decimal(0))
        if extra.amount - allowed > tolerance:
            why = "not booked or evidenced" if allowed == 0 else f"contract {allowed}"
            findings.append(
                Finding(
                    type=FindingType.UNBOOKED_EXTRA,
                    shipment_ref=line.shipment_ref,
                    detail=f"{extra.code} {extra.amount}: {why}",
                    overcharge=money(extra.amount - allowed),
                )
            )
    return findings


def audit_invoice_totals(invoice: InvoiceExtraction) -> list[Finding]:
    findings = []
    expected_vat = money(invoice.net_total * VAT_RATE)
    if invoice.vat_total - expected_vat > Decimal("0.01"):
        findings.append(
            Finding(
                type=FindingType.VAT_ARITHMETIC,
                detail=f"VAT {invoice.vat_total} vs 20% of net = {expected_vat}",
                overcharge=money(invoice.vat_total - expected_vat),
            )
        )
    if not invoice.vat_number_valid:
        findings.append(
            Finding(
                type=FindingType.INVALID_VAT_NUMBER,
                detail=f"{invoice.carrier_vat_number} fails the HMRC check-digit test",
            )
        )
    return findings

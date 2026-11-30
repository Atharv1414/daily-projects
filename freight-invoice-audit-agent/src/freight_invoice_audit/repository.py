"""Read access to the shipper's systems (TMS bookings, contracts) and the AP ledger."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from freight_invoice_audit.domain import Decision, RateCard, Shipment
from freight_invoice_audit.errors import NotFoundError


@dataclass
class LedgerEntry:
    invoice_number: str
    carrier: str
    decision: Decision
    amount: Decimal
    detail: dict[str, Any]
    approved_by: str
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


class Repository:
    def __init__(
        self,
        shipments: dict[str, Shipment],
        cards: dict[str, RateCard],
        paid_invoices: set[tuple[str, str]] | None = None,
    ) -> None:
        self.shipments = shipments
        self.cards = cards
        self.paid = set(paid_invoices or set())
        self.ledger: list[LedgerEntry] = []

    @classmethod
    def load(cls, data_dir: Path) -> Repository:
        shipments = {
            s["ref"]: Shipment.model_validate(s)
            for s in json.loads((data_dir / "shipments.json").read_text())
        }
        cards = {
            c["carrier"]: RateCard.model_validate(c)
            for c in json.loads((data_dir / "rate_cards.json").read_text())
        }
        paid = {tuple(p) for p in json.loads((data_dir / "paid_invoices.json").read_text())}
        return cls(shipments, cards, paid)  # type: ignore[arg-type]

    def shipment(self, ref: str) -> Shipment | None:
        return self.shipments.get(ref)

    def card(self, carrier: str) -> RateCard:
        for name, card in self.cards.items():
            if name.casefold() == carrier.strip().casefold():
                return card
        raise NotFoundError(
            f"No contract with a carrier called {carrier!r}. Known: {', '.join(self.cards)}"
        )

    def is_duplicate(self, carrier: str, invoice_number: str) -> bool:
        key = (carrier.strip().casefold(), invoice_number.strip().upper())
        return key in {(c.casefold(), n.upper()) for c, n in self.paid} or any(
            (e.carrier.casefold(), e.invoice_number.upper()) == key for e in self.ledger
        )

    def record(self, entry: LedgerEntry) -> None:
        if self.is_duplicate(entry.carrier, entry.invoice_number):
            raise ValueError(f"{entry.invoice_number} already has a decision")
        self.ledger.append(entry)
        if entry.decision == Decision.APPROVE:
            self.paid.add((entry.carrier, entry.invoice_number))

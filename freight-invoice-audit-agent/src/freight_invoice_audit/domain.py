"""Domain models. Invoices are validated with Pydantic so a bad extraction fails loudly."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from freight_invoice_audit.vat import is_valid_uk_vat, normalise

PENNY = Decimal("0.01")
VAT_RATE = Decimal("0.20")


def money(value: Decimal) -> Decimal:
    return value.quantize(PENNY)


class Accessorial(StrEnum):
    TAIL_LIFT = "TAIL_LIFT"
    TIMED = "TIMED"
    WAITING = "WAITING"
    POD_PAPER = "POD_PAPER"


class Service(StrEnum):
    PALLET_24 = "PALLET_24"
    PALLET_48 = "PALLET_48"


class Charge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Accessorial
    amount: Decimal = Field(ge=0, decimal_places=2)


class InvoiceLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shipment_ref: str = Field(pattern=r"^SHP-\d{6}$")
    service: Service
    pallets: int = Field(ge=1, le=26)
    weight_kg: int = Field(ge=1, le=26_000)
    base_charge: Decimal = Field(ge=0, decimal_places=2)
    fuel_surcharge: Decimal = Field(ge=0, decimal_places=2)
    extras: list[Charge] = Field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return money(
            self.base_charge
            + self.fuel_surcharge
            + sum((c.amount for c in self.extras), Decimal(0))
        )


class InvoiceExtraction(BaseModel):
    """What the model must produce from an invoice document. Totals must reconcile."""

    model_config = ConfigDict(extra="forbid")
    invoice_number: str = Field(min_length=3, max_length=30)
    carrier: str = Field(min_length=3)
    carrier_vat_number: str
    invoice_date: date
    lines: list[InvoiceLine] = Field(min_length=1, max_length=50)
    net_total: Decimal = Field(gt=0, decimal_places=2)
    vat_total: Decimal = Field(ge=0, decimal_places=2)
    gross_total: Decimal = Field(gt=0, decimal_places=2)

    @field_validator("carrier_vat_number")
    @classmethod
    def _vat_format(cls, value: str) -> str:
        value = normalise(value)
        if not value.startswith("GB") or len(value) != 11:
            raise ValueError("VAT number must look like GB123456789 (copy it exactly as printed)")
        return value

    @model_validator(mode="after")
    def _reconcile(self) -> InvoiceExtraction:
        line_sum = money(sum((line.total for line in self.lines), Decimal(0)))
        problems = []
        if abs(line_sum - self.net_total) > PENNY:
            problems.append(f"lines add up to {line_sum} but net_total is {self.net_total}")
        if abs(self.net_total + self.vat_total - self.gross_total) > PENNY:
            problems.append(
                f"net_total {self.net_total} + vat_total {self.vat_total} != gross_total "
                f"{self.gross_total}"
            )
        if problems:
            raise ValueError("; ".join(problems) + ". Re-read the totals from the document.")
        return self

    @property
    def vat_number_valid(self) -> bool:
        return is_valid_uk_vat(self.carrier_vat_number)


class Shipment(BaseModel):
    ref: str
    carrier: str
    booked_on: date
    service: Service
    origin_postcode: str
    destination_postcode: str
    zone: str
    pallets: int
    weight_kg: int
    tail_lift_booked: bool
    timed_booked: bool
    waiting_minutes: int
    delivered_on: date | None
    pod_signed_by: str | None


class RateCard(BaseModel):
    carrier: str
    first_pallet: dict[str, dict[Service, Decimal]]  # zone -> service -> £
    extra_pallet: dict[str, dict[Service, Decimal]]
    heavy_per_100kg: Decimal  # per 100 kg above 1,000 kg a pallet
    fuel_percent_by_month: dict[str, Decimal]  # "2026-10" -> 14.5
    accessorials: dict[Accessorial, Decimal]


class FindingType(StrEnum):
    FUEL_RATE = "fuel_rate"
    BASE_RATE = "base_rate"
    UNBOOKED_EXTRA = "unbooked_extra"
    QUANTITY_MISMATCH = "quantity_mismatch"
    NO_POD = "no_pod"
    UNKNOWN_SHIPMENT = "unknown_shipment"
    VAT_ARITHMETIC = "vat_arithmetic"
    INVALID_VAT_NUMBER = "invalid_vat_number"
    DUPLICATE = "duplicate"


class Finding(BaseModel):
    type: FindingType
    shipment_ref: str | None = None
    detail: str
    overcharge: Decimal = Decimal("0.00")

    @property
    def disputable(self) -> bool:
        """Money we can claim back with a credit note, as opposed to something a person must look
        at.
        """
        return self.overcharge > 0


class Decision(StrEnum):
    APPROVE = "approve"
    DISPUTE = "dispute"
    REVIEW = "review"

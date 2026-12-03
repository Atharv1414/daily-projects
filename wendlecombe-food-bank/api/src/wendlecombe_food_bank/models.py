"""Request and response models. These are the API contract; contract/examples.json records
real responses that the web tests replay."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .catalogue import ITEMS_BY_SKU, Category, Diet

VOUCHER_PATTERN = r"^WFB-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$"
"""Voucher codes avoid I, O, 0 and 1 so they can be read out over the phone."""

DonationSource = Literal["supermarket", "church", "school", "public", "business"]
ShelfStatus = Literal["urgent", "low", "ok", "plenty"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---- donations ---------------------------------------------------------------------------


class DonationLine(Strict):
    sku: str
    quantity: int = Field(ge=1, le=500)
    best_before: date

    @field_validator("sku")
    @classmethod
    def known_sku(cls, value: str) -> str:
        if value not in ITEMS_BY_SKU:
            raise ValueError(f"unknown item '{value}'")
        return value


class DonationIn(Strict):
    source: DonationSource
    donor: str = Field(min_length=2, max_length=80)
    lines: list[DonationLine] = Field(min_length=1)


class DonationReceipt(BaseModel):
    id: str
    received_on: date
    source: DonationSource
    donor: str
    items: int
    kilograms: float
    rejected: list[str]
    """Lines that were not added to stock (already past the policy limit), explained."""
    replayed: bool = False


# ---- stock -------------------------------------------------------------------------------


class Batch(BaseModel):
    id: str
    sku: str
    name: str
    category: Category
    quantity: int
    best_before: date
    usable_until: date
    days_left: int


class BatchPage(BaseModel):
    items: list[Batch]
    total: int
    page: int
    page_size: int


class ShelfCategory(BaseModel):
    category: Category
    label: str
    units: int
    daily_use: float
    days_of_cover: float | None
    status: ShelfStatus
    hint: str


class Shelf(BaseModel):
    as_of: date
    categories: list[ShelfCategory]
    needs: list[ShelfCategory]
    """Categories marked urgent or low, most urgent first: the public 'we need' list."""


# ---- vouchers and parcels ----------------------------------------------------------------


class Voucher(BaseModel):
    code: str
    agency: str
    issued_on: date
    expires_on: date
    status: Literal["issued", "redeemed", "void"]
    adults: int
    children: int
    diets: list[Diet]
    redemptions_in_window: int


class ParcelRequest(Strict):
    voucher: str = Field(pattern=VOUCHER_PATTERN)
    adults: int | None = Field(default=None, ge=1, le=10)
    children: int | None = Field(default=None, ge=0, le=10)
    diets: list[Diet] | None = None
    """Overrides for what the voucher says (households change); omitted means use voucher."""
    override_review: bool = False

    @model_validator(mode="after")
    def household_size(self) -> ParcelRequest:
        if (self.adults or 0) + (self.children or 0) > 12:
            raise ValueError("a household has at most 12 people")
        return self


class Allocation(BaseModel):
    batch_id: str
    sku: str
    name: str
    quantity: int
    best_before: date
    past_best_before: bool


class PlannedLine(BaseModel):
    category: Category
    label: str
    wanted: int
    packed: int
    substituted_from: Category | None = None
    allocations: list[Allocation]


class ParcelPlan(BaseModel):
    voucher: str
    adults: int
    children: int
    diets: list[Diet]
    lines: list[PlannedLine]
    items_wanted: int
    items_packed: int
    short: list[str]
    kilograms: float


class Parcel(ParcelPlan):
    id: str
    status: Literal["packed", "collected", "cancelled"]
    packed_on: date
    reviewed_by_coordinator: bool


# ---- statistics --------------------------------------------------------------------------


class WeekStat(BaseModel):
    week_start: date
    parcels: int
    people: int
    donated_kg: float
    written_off_kg: float


class SourceShare(BaseModel):
    source: DonationSource
    kilograms: float
    share: float


class Stats(BaseModel):
    as_of: date
    weeks: list[WeekStat]
    sources: list[SourceShare]
    totals: dict[str, float]

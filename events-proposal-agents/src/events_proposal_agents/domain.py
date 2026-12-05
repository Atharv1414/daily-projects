"""Domain models. Money is integer pence; dates are ISO dates."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Layout = Literal["theatre", "classroom", "cabaret", "banquet", "boardroom"]
Package = Literal["day_conference", "residential_conference", "dinner"]
Dietary = Literal["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free", "halal", "kosher"]


class FunctionRoom(BaseModel):
    id: str
    name: str
    capacity: dict[str, int]  # layout -> maximum people
    hire_pence: int  # room hire for a day, included in the day delegate rate
    minimum_spend_pence: int


class Menu(BaseModel):
    id: str
    name: str
    price_pence: int  # per head
    suitable_for: list[str]  # dietary needs the kitchen can fully cover with this menu
    contains: list[str]  # allergens present in the standard menu


class Venue(BaseModel):
    id: str
    name: str
    city: str
    bedrooms: int
    ddr_pence: int  # day delegate rate per person per day
    bedroom_pence: int  # bed and breakfast per room per night
    rooms: list[FunctionRoom]
    menus: list[Menu]


class Requirements(BaseModel):
    """What the customer asked for, extracted from their email. Never contains instructions."""

    model_config = ConfigDict(extra="forbid")
    organisation: str = Field(default="", max_length=120)
    attendees: int = Field(ge=1, le=2000)
    start_date: date
    days: int = Field(default=1, ge=1, le=5)
    package: Package = "day_conference"
    layout: Layout = "theatre"
    bedrooms: int = Field(default=0, ge=0, le=500)
    cities: list[str] = Field(default_factory=list)
    dietary: list[Dietary] = Field(default_factory=list)
    budget_pp_pence: int | None = Field(default=None, ge=0)
    discount_percent_requested: int = Field(default=0, ge=0, le=100)


class QuoteLine(BaseModel):
    label: str
    pence: int


class Quote(BaseModel):
    id: str
    venue_id: str
    room_id: str
    start_date: date
    days: int
    delegates: int
    bedrooms: int
    menu_id: str | None
    lines: list[QuoteLine]
    discount_percent: int = 0
    subtotal_pence: int
    vat_pence: int
    total_pence: int
    deposit_pence: int


class Proposal(BaseModel):
    """What the orchestrator submits for review. The reviewer checks every field against the
    evidence the tools produced in this run."""

    model_config = ConfigDict(extra="forbid")
    status: Literal["proposal", "decline"]
    venue_id: str | None = None
    room_id: str | None = None
    quote_id: str | None = None
    menu_id: str | None = None
    hold_id: str | None = None
    alternatives: list[str] = Field(default_factory=list)
    dietary_covered: list[str] = Field(default_factory=list)
    escalations: list[str] = Field(default_factory=list)
    customer_message: str = Field(min_length=20, max_length=4000)

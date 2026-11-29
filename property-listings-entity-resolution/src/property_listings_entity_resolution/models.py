"""Domain objects shared by every stage of the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class Source(StrEnum):
    """The three feeds. Each has its own format, quirks and level of trust."""

    HOMEFINDER = "homefinder"  # national portal, CSV export, single-line addresses
    NESTWISE = "nestwise"  # national portal, JSON lines, structured addresses, prices in pence
    AGENT = "agent"  # a group of high-street agents, XML, most accurate but least complete


class PropertyType(StrEnum):
    DETACHED = "detached"
    SEMI = "semi-detached"
    TERRACED = "terraced"
    FLAT = "flat"
    BUNGALOW = "bungalow"
    UNKNOWN = "unknown"


class RawListing(BaseModel):
    """A listing as parsed from a feed, before normalisation. Failures go to quarantine."""

    source: Source
    source_id: str = Field(min_length=1, max_length=64)
    feed_date: date
    address: str = Field(min_length=3, max_length=200)
    postcode: str | None = None
    price_pence: int = Field(gt=0, lt=10_000_000_000)
    bedrooms: int | None = Field(default=None, ge=0, le=20)
    property_type: str | None = None
    agent_name: str | None = None
    status: str = "for_sale"
    description: str = ""

    @field_validator("status")
    @classmethod
    def _status(cls, value: str) -> str:
        allowed = {"for_sale", "under_offer", "sold_stc", "withdrawn"}
        if value not in allowed:
            raise ValueError(f"status must be one of {sorted(allowed)}")
        return value


@dataclass(frozen=True, slots=True)
class Listing:
    """A normalised listing: the unit that gets matched."""

    listing_id: str  # f"{source}:{source_id}"
    source: Source
    feed_date: date
    flat: str | None
    house_number: str | None
    house_name: str | None
    street: str
    town: str
    postcode: str | None
    price_pence: int
    bedrooms: int | None
    property_type: PropertyType
    status: str
    description: str

    @property
    def outward(self) -> str | None:
        return self.postcode.split(" ")[0] if self.postcode else None

    @property
    def sector(self) -> str | None:
        """Postcode sector, e.g. "LS6 2" — about 3,000 addresses, a good blocking key."""
        return self.postcode[:-2] if self.postcode else None


@dataclass(frozen=True, slots=True)
class Comparison:
    """How two listings compare, field by field, as discrete agreement levels."""

    left: str
    right: str
    levels: tuple[int, ...]


@dataclass(slots=True)
class MatchResult:
    left: str
    right: str
    weight: float
    probability: float
    decision: str  # "match", "review" or "non_match"


@dataclass(slots=True)
class GoldenRecord:
    entity_id: str
    address: str
    postcode: str | None
    bedrooms: int | None
    property_type: PropertyType
    asking_price_pence: int
    status: str
    first_seen: date
    last_seen: date
    sources: tuple[str, ...]
    listing_count: int
    provenance: dict[str, str] = field(default_factory=dict)

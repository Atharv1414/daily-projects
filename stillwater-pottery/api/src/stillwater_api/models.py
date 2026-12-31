"""Request and response shapes. Pydantic does the obvious checks; `firing.py` and
`service.py` do the ones that need the rulebook."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SegmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_c: Annotated[float, Field(ge=20, le=1400)]
    rate_c_per_hour: Annotated[float, Field(gt=0, le=600)]
    hold_minutes: Annotated[float, Field(ge=0, le=600)] = 0.0


class ScheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segments: Annotated[list[SegmentIn], Field(min_length=1, max_length=12)]
    glaze_firing: bool = True


class WarningOut(BaseModel):
    code: str
    message: str
    segment: int | None = None


class AssessmentOut(BaseModel):
    peak_c: float
    total_minutes: float
    total_hours: float
    heatwork: float
    cone_equivalent: float
    cone_reached: str | None
    cone_margin_c: float
    soak_minutes: float
    warnings: list[WarningOut]


class BookingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member: Annotated[str, Field(min_length=3, max_length=16)]
    litres: Annotated[float, Field(gt=0, le=200)]
    pieces: Annotated[int, Field(ge=1, le=100)]
    glaze_ids: Annotated[list[str], Field(max_length=6)] = []
    note: Annotated[str, Field(max_length=200)] = ""

    @field_validator("member")
    @classmethod
    def tidy_member(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("glaze_ids")
    @classmethod
    def unique_glazes(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("the same glaze is listed twice")
        return value


class BookingOut(BaseModel):
    reference: str
    firing_id: str
    member: str
    litres: float
    pieces: int
    glaze_ids: list[str]
    note: str
    booked_at: datetime
    replayed: bool = False


class FiringOut(BaseModel):
    id: str
    kiln_id: str
    kiln_name: str
    type: str
    cone: str
    status: Literal["open", "loading", "firing", "cooling", "done", "cancelled"]
    starts_at: datetime
    capacity_litres: float
    booked_litres: float
    remaining_litres: float
    bookings: int


class GlazeOut(BaseModel):
    id: str
    name: str
    base: str
    finish: str
    colourant: str
    cones: list[str]
    opacity: float
    colour: str
    food_safe: bool
    notes: str


class PageOut(BaseModel):
    items: list[GlazeOut]
    total: int
    offset: int
    limit: int


class LayerOut(BaseModel):
    under: str
    over: str
    cone: str
    verdict: str
    finish: str
    colour: str
    run_risk: float
    crawl_risk: float
    notes: list[str]


class KilnLoadRow(BaseModel):
    week_starting: str
    kiln_id: str
    firings: int
    booked_litres: float
    capacity_litres: float
    utilisation: float
